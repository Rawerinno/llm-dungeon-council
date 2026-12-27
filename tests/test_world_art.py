import base64
import http.client
import json
from http.server import ThreadingHTTPServer
from dungeon.server import handler_for
import tempfile
import threading
import time
import unittest
from pathlib import Path
from dungeon import engine, world
from dungeon.art import ArtManager, image_prompt, validate_png, parameters, settings
from dungeon.campaigns import Manager, create, run_branch
from dungeon.store import Store
from test_dungeon import setup_payload, fake_env, M, valid

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a0yQAAAAASUVORK5CYII=")

class WorldTests(unittest.TestCase):
    def test_persistent_npc_and_quest(self):
        c=create({**setup_payload(),"archetype":"scout","npc_name":"Ari","npc_description":"Keeper"})
        a=c["branches"][M[0]]["state"]
        b=c["branches"][M[1]]["state"]
        self.assertEqual(a["character"]["attributes"]["agility"],3)
        def event(s,kind,target,detail,allowed=None):
            return world.apply_event(s,{"allowed_events":allowed or [kind]},{"kind":kind,"target":target,"detail":detail})
        a,err=event(a,"relationship","ARI","Shared a map")
        self.assertIsNone(err);self.assertEqual(a["npcs"][0]["trust"],1);self.assertEqual(b["npcs"][0]["trust"],0)
        q=a["quests"][0]["title"]
        a,err=event(a,"quest_progress",q,"First clue");self.assertIsNone(err)
        same,err=event(a,"quest_progress",q,"FIRST CLUE")
        self.assertIsNotNone(err);self.assertEqual(same,a)
        for clue in ["Second clue","Third clue"]:
            a,err=event(a,"quest_progress",q,clue);self.assertIsNone(err)
        self.assertEqual(a["quests"][0]["status"],"completed")
        a,err=event(a,"location","","Forest");self.assertIsNone(err);self.assertIn("Forest",a["places"])
        same,err=event(a,"relationship","Ari","Talk");self.assertIsNotNone(err);self.assertEqual(same,a)
        same,err=event(a,"world_fact","","A storm",["clue"]);self.assertIsNotNone(err);self.assertEqual(same,a)
    def test_legacy_campaign(self):
        c=create(setup_payload("live"),fake_env())
        c["rules"]=engine.RULES_VERSION
        c["branches"][M[0]]["state"]=engine.initial_state("Gate")
        r=run_branch(c,M[0],{"kind":"rest","text":"Rest"},lambda *args:(valid(),{}))
        self.assertEqual(r["status"],"ok")
    def test_art_validation(self):
        self.assertEqual(validate_png(PNG),PNG)
        with self.assertRaises(ValueError):validate_png(b"bad")
        c=create({**setup_payload(),"character_name":"Sable","appearance":"Blue cloak"})
        self.assertIn("Blue cloak",image_prompt(c,"portrait"))
        self.assertIn(c["scenario"],image_prompt(c,"world"))

class ArtTests(unittest.TestCase):
    def test_atomic_pair_and_failure(self):
        with tempfile.TemporaryDirectory() as temp:
            mgr=Manager(Store(Path(temp)/"campaigns.sqlite3"),status=fake_env)
            campaign=mgr.create(setup_payload())
            ident=campaign["id"];entered=threading.Event();release=threading.Event()
            def generator(c,kind):
                entered.set();release.wait(2);return PNG
            art=ArtManager(mgr,generator)
            art.start(ident);self.assertTrue(entered.wait(1))
            self.assertEqual(art.snapshot(ident)["source"],"none")
            with self.assertRaises(ValueError):mgr.start(ident,{"kind":"rest","text":"Rest","expected_turn":0})
            release.set()
            def wait():
                deadline=time.monotonic()+3
                while time.monotonic()<deadline:
                    x=art.snapshot(ident)
                    if not x["pending"]:return x
                    time.sleep(.01)
                self.fail("Art job did not finish")
            original=wait()["manifest"]
            self.assertIsNotNone(original);self.assertEqual(art.image(ident,"world"),PNG)
            self.assertEqual(ArtManager(mgr).snapshot(ident)["manifest"],original)
            def fail(c,kind):
                if kind=="portrait":raise ValueError("fixture")
                return PNG
            art.generator=fail;art.start(ident);x=wait()
            self.assertIsNotNone(x["error"]);self.assertEqual(x["manifest"],original);self.assertEqual(art.image(ident,"portrait"),PNG)

class AutomaticIllustrationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.manager=Manager(Store(Path(self.temp.name)/"campaigns.sqlite3"),status=fake_env)
    def wait(self, ident):
        deadline=time.monotonic()+4
        while time.monotonic()<deadline:
            x=self.manager.snapshot(ident)
            if not x["pending"] and not self.manager.art_pending:
                return
            time.sleep(.01)
        self.fail("Job did not finish")
    def test_quality_and_settings(self):
        for payload in ({"auto_start":1},{"quality":"ultra"},{"unknown":True}):
            with self.assertRaises(ValueError):settings({"illustrations":payload})
        c=create({**setup_payload(),"illustrations":{"auto_start":True,"quality":"fast"}})
        self.assertEqual(parameters(c,"world")["width"],768)
        self.assertEqual(parameters(c,"portrait")["height"],576)
        self.assertIn(c["starting_world"]["places"][0],parameters(c,"world")["prompt"])
    def test_http_create_automatically_generates_and_serves_both_images(self):
        calls=[]
        def generator(c,kind):
            calls.append((kind,parameters(c,kind)["prompt"]))
            return PNG
        server=ThreadingHTTPServer(("127.0.0.1",0),handler_for(self.manager,status=fake_env,art_generator=generator,allow_fixtures=True))
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        def request(path,body=None):
            cn=http.client.HTTPConnection("127.0.0.1",server.server_address[1],timeout=5)
            cn.request("GET" if body is None else "POST",path,body=None if body is None else json.dumps(body),headers={} if body is None else {"Content-Type":"application/json"})
            r=cn.getresponse();data=r.read();status=r.status;cn.close();return status,data
        self.assertTrue(json.loads(request("/api/art/status")[1])["ready"])
        code,raw=request("/api/campaigns",{**setup_payload(),"scenario":"A city suspended above a frozen ocean","appearance":"A red coat","illustrations":{"auto_start":True}})
        self.assertEqual(code,201)
        ident=json.loads(raw)["campaign"]["id"];self.wait(ident)
        data=json.loads(request("/api/campaigns/"+ident)[1])
        self.assertEqual(data["art"]["source"],"local-generated")
        self.assertEqual(len(calls),2);self.assertIn("frozen ocean",calls[0][1]);self.assertIn("red coat",calls[1][1])
        self.assertEqual(request("/api/campaigns/"+ident+"/art/world"),(200,PNG))
        self.assertEqual(request("/api/campaigns/"+ident+"/art/portrait"),(200,PNG))
        self.assertEqual(request("/Image-Setup.cmd")[0],200)
    def test_offline_fallback_and_stop(self):
        c=self.manager.create({**setup_payload(),"illustrations":{"auto_start":True}})
        ident=c["id"];calls=[]
        art=ArtManager(self.manager,lambda c,k:calls.append(k) or PNG,probe=lambda:{"ready":False,"message":"Missing checkpoint"})
        art.start(ident,automatic=True);self.wait(ident)
        self.assertEqual(calls,[]);self.assertEqual(art.snapshot(ident)["error"],"Missing checkpoint")
        entered=threading.Event();release=threading.Event()
        def generator(c,k):
            calls.append(k);entered.set();release.wait(2);return PNG
        art=ArtManager(self.manager,generator)
        art.start(ident);self.assertTrue(entered.wait(1));art.stop(ident);release.set()
        self.wait(ident);self.assertEqual(calls,["world"]);self.assertIsNone(art.manifest(ident))
        self.assertIn("stopped",art.snapshot(ident)["error"])
    def test_event_images_are_branch_specific_and_saved_after_turn(self):
        c=self.manager.create({**setup_payload(),"seed":1,"illustrations":{"auto_events":True}})
        ident=c["id"];calls=[]
        def generator(c,k):
            calls.append((c["_illustrated_event"]["model"],k,parameters(c,k)["prompt"]));return PNG
        art=ArtManager(self.manager,generator)
        self.manager.start(ident,{"kind":"travel","text":"Cross the gate","expected_turn":0})
        self.wait(ident)
        self.assertEqual(len(calls),2)
        self.assertEqual({x[0] for x in calls},set(c["models"]))
        events=art.events(ident);self.assertEqual(len(events),2);self.assertEqual(art.event_image(ident,0,1),PNG)
        self.assertEqual(self.manager.snapshot(ident)["campaign"]["turn"],1)
        self.assertEqual(len(ArtManager(self.manager).events(ident)),2)
        with self.assertRaises(ValueError):art.start_event(ident,c["models"][0],1)
        self.assertEqual(art.event_image(ident,5,100),None)
    def test_refinement_is_optional_and_recorded(self):
        c=self.manager.create({**setup_payload("live"),"illustrations":{"refine":True}})
        seen=[]
        def generator(c,k):
            seen.append(parameters(c,k)["prompt"]);return PNG
        art=ArtManager(self.manager,generator,refiner=lambda c:{"world":"Refined world","portrait":"Refined character"})
        art.start(c["id"]);self.wait(c["id"])
        self.assertIn("Refined world",seen[0]);self.assertIn("Refined character",seen[1])
        self.assertIn(c["scenario"],seen[0]);self.assertIn(c["character"]["appearance"],seen[1])
        self.assertEqual(art.manifest(c["id"])["prompt_source"],"ollama:"+c["models"][0])

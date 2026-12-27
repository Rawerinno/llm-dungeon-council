import base64
import tempfile
import threading
import time
import unittest
from pathlib import Path
from dungeon import engine, world
from dungeon.art import ArtManager, image_prompt, validate_png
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
            self.assertEqual(art.snapshot(ident)["source"],"preset")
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

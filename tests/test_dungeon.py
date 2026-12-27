import copy
import http.client
import json
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from dungeon import engine, ollama
from dungeon.campaigns import Manager, create, metrics, run_branch
from dungeon.server import handler_for
from dungeon.store import Store

M = list(engine.MODELS)
def setup_payload(mode="demo", models=None):
    return {"title": "Trial", "scenario": "A village with a locked tower.", "location": "Gate",
            "models": models or M[:2], "mode": mode, "seed": 42, "concurrency": 2}

def fake_env():
    return {"available": True, "version": "fixture", "models": {m: {"installed": True, "digest": "mock"} for m in M}}

def valid(event=None):
    return json.dumps({"narrative": "The tower is silent.", "choices": ["Look closer", "Speak to the keeper"],
                       "event": event or {"kind": "none", "detail": ""}})

class RulesTests(unittest.TestCase):
    def test_seed_and_initial_state(self):
        for turn in range(1, 101):
            self.assertEqual(engine.die(42,turn),engine.die(42,turn))
            self.assertIn(engine.die(42,turn),range(1,21))
        a=engine.initial_state("Gate")
        b,roll=engine.resolve(a,42,1,"investigate")
        self.assertEqual(a["turn"],0)
        self.assertEqual(b["turn"],1)
        self.assertEqual(roll["roll"],engine.die(42,1))
        self.assertEqual(roll["success"],roll["roll"]+2>=11)
    def test_failed_challenge_and_rest(self):
        seed=next(s for s in range(100) if engine.die(s,1)+2<11)
        state=engine.initial_state("Gate")
        s,out=engine.resolve(state,seed,1,"challenge")
        self.assertFalse(out["success"]);self.assertEqual(out["allowed_event"],"none")
        self.assertEqual(s["hp"],10)
        s,out=engine.resolve(s,seed,2,"rest")
        self.assertEqual(s["hp"],12);self.assertEqual(s["supplies"],2)
        s["supplies"]=0;s["hp"]=4
        s,out=engine.resolve(s,seed,3,"rest")
        self.assertEqual(s["hp"],4);self.assertFalse(out["success"])
    def test_death(self):
        seed=next(s for s in range(100) if engine.die(s,1)+2<11)
        s=engine.initial_state("Gate");s["hp"]=2
        s,out=engine.resolve(s,seed,1,"challenge")
        self.assertEqual(s["status"],"ended");self.assertEqual(s["hp"],0)
        x,o=engine.resolve(s,seed,2,"rest")
        self.assertEqual(x["hp"],0);self.assertEqual(x["turn"],2)
    def test_event_validation(self):
        state=engine.initial_state("Gate")
        s,e=engine.apply_event(state,{"allowed_event":"clue"},{"kind":"item","detail":"Key"})
        self.assertIsNotNone(e);self.assertEqual(s,state)
        s,e=engine.apply_event(state,{"allowed_event":"clue"},{"kind":"clue","detail":"Tracks"})
        self.assertIsNone(e);self.assertEqual(s["clues"],["Tracks"]);self.assertEqual(state["clues"],[])
        s,e=engine.apply_event(s,{"allowed_event":"clue"},{"kind":"clue","detail":"TRACKS"})
        self.assertIsNotNone(e);self.assertEqual(s["clues"],["Tracks"])
    def test_strict_output(self):
        self.assertEqual(engine.parse_output(valid())["event"]["kind"],"none")
        for raw in ('{"narrative":"a","narrative":"b"}','{"x": NaN}', 'null', '[]',
                    valid({"kind":"heal","detail":"99 HP"}),valid({"kind":"none","detail":"extra"}),
                    json.dumps({"narrative":"x","choices":["one"],"event":{"kind":"none","detail":""}})):
            with self.subTest(raw=raw),self.assertRaises(ValueError):engine.parse_output(raw)
    def test_create_invalid(self):
        for change in ({"models":[M[0],M[0]]},{"seed":True},{"concurrency":9},{"scenario":" "},{"mode":"cloud"}):
            with self.subTest(change=change),self.assertRaises(ValueError):create({**setup_payload(),**change})
        with self.assertRaises(ValueError):create(setup_payload("live"),{"available":False})
    def test_initial_independent_branches(self):
        c=create(setup_payload())
        c["branches"][M[0]]["state"]["clues"].append("different")
        self.assertEqual(c["branches"][M[1]]["state"]["clues"],[])
    def test_rule_violation_and_invalid_model(self):
        c=create(setup_payload("live"),fake_env())
        action={"kind":"rest","text":"Rest at the gate."}
        r=run_branch(c,M[0],action,lambda *args:(valid({"kind":"item","target":"","detail":"Sword"}),{}))
        self.assertEqual(r["status"],"rule_violation");self.assertNotIn("Sword",r["state"]["inventory"])
        r=run_branch(c,M[0],action,lambda *args:("not JSON",{}))
        self.assertEqual(r["status"],"invalid_output");self.assertEqual(r["state"]["supplies"],2)
        def fail(*args):raise OSError("fixture")
        r=run_branch(c,M[0],action,fail);self.assertEqual(r["status"],"inference_error")
    def test_live_request_contract(self):
        calls=[]
        old=ollama.request
        try:
            ollama.request=lambda path,data=None,timeout=300: calls.append((path,data)) or {"message":{"content":valid()},"eval_count":25}
            raw,tokens=ollama.generate("qwen3:4b","s","p",42)
            self.assertEqual(tokens,{"eval_count":25})
            self.assertFalse(calls[0][1]["think"]);self.assertEqual(calls[0][1]["keep_alive"],0)
            self.assertEqual(calls[0][1]["format"],engine.SCHEMA)
        finally:ollama.request=old

class ManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/"test.sqlite3"
        self.store=Store(self.path);self.manager=Manager(self.store,status=fake_env)
    def wait(self, ident):
        deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            x=self.manager.snapshot(ident)
            if x["pending"] is None:return x
            time.sleep(.01)
        self.fail("Turn did not finish")
    def test_complete_reopen_metrics(self):
        c=self.manager.create(setup_payload(models=M));ident=c["id"]
        self.manager.start(ident,{"kind":"investigate","text":"Look for signs","expected_turn":0})
        x=self.wait(ident);self.assertIsNone(x["last_error"])
        self.assertEqual(x["campaign"]["turn"],1)
        rolls={b["history"][0]["mechanics"]["roll"] for b in x["campaign"]["branches"].values()}
        self.assertEqual(len(rolls),1);self.assertEqual(len(x["metrics"]),6)
        self.assertTrue(all(r["valid_json"]==1 for r in x["metrics"]))
        self.assertEqual(Store(self.path).get(ident),x["campaign"])
        with self.assertRaises(ValueError):self.manager.start(ident,{"kind":"talk","text":"Ask","expected_turn":0})
        self.manager.start(ident,{"kind":"rest","text":"Rest","expected_turn":1})
        x=self.wait(ident);self.assertEqual(x["campaign"]["turn"],2);self.assertEqual(x["metrics"][0]["attempted"],2)
    def test_busy_and_failed_save(self):
        c=self.manager.create(setup_payload("live"));ident=c["id"]
        entered=threading.Event();release=threading.Event()
        def gen(*args):
            entered.set();release.wait(2);return valid({"kind":"none","target":"","detail":""}),{}
        self.manager.generate=gen
        self.manager.start(ident,{"kind":"talk","text":"Ask","expected_turn":0});self.assertTrue(entered.wait(1))
        with self.assertRaises(ValueError):self.manager.start(ident,{"kind":"talk","text":"Ask","expected_turn":0})
        old=self.store.save
        self.store.save=lambda *args: (_ for _ in ()).throw(OSError("fixture"))
        release.set()
        x=self.wait(ident);self.assertEqual(x["campaign"]["turn"],0);self.assertIsNotNone(x["last_error"])
        self.store.save=old
    def test_live_branch_specific_context(self):
        c=self.manager.create(setup_payload("live",M[:2]));ident=c["id"]
        calls=[]
        def gen(model,system,prompt,seed):
            calls.append((model,json.loads(prompt),seed))
            return valid({"kind":"none","target":"","detail":""}),{"eval_count":8}
        self.manager.generate=gen
        for turn in range(2):
            self.manager.start(ident,{"kind":"talk","text":"Ask","expected_turn":turn})
            self.wait(ident)
        self.assertEqual(len(calls),4)
        self.assertEqual({a[2] for a in calls[:2]},{43})
        self.assertEqual(len(calls[-1][1]["recent_turns"]),1)
        self.assertEqual(calls[-1][1]["resolved_outcome"]["roll"],engine.die(42,2))

class HTTPTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.manager=Manager(Store(Path(self.temp.name)/"test.sqlite3"),status=fake_env)
        self.server=ThreadingHTTPServer(("127.0.0.1",0),handler_for(self.manager,status=fake_env,allow_fixtures=True))
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.addCleanup(self.server.server_close);self.addCleanup(self.server.shutdown)
    def req(self,path,method="GET",body=None,headers=None):
        c=http.client.HTTPConnection("127.0.0.1",self.server.server_address[1],timeout=5)
        h={} if headers is None else dict(headers)
        if body is not None:h["Content-Type"]="application/json";body=json.dumps(body).encode()
        c.request(method,path,body,h);r=c.getresponse();data=r.read();code=r.status;headers=dict(r.getheaders());c.close()
        return code,data,headers
    def test_static_and_status(self):
        code,data,h=self.req("/");self.assertEqual(code,200);self.assertIn(b"Dungeon Council",data)
        self.assertIn("Content-Security-Policy",h)
        code,data,_=self.req("/api/status");self.assertEqual(code,200);self.assertEqual(len(json.loads(data)["catalog"]),6)
        self.assertEqual(self.req("/../README.md")[0],404)
    def test_local_restrictions(self):
        self.assertEqual(self.req("/",headers={"Host":"evil.example"})[0],403)
        self.assertEqual(self.req("/api/campaigns","POST",setup_payload(),{"Origin":"https://evil.example"})[0],403)
    def test_campaign_flow(self):
        code,data,_=self.req("/api/campaigns","POST",setup_payload());self.assertEqual(code,201)
        ident=json.loads(data)["campaign"]["id"]
        self.assertEqual(self.req("/api/campaigns/"+ident+"/turn","POST",{"kind":"investigate","text":"Look","expected_turn":0})[0],202)
        for _ in range(100):
            code,data,_=self.req("/api/campaigns/"+ident)
            x=json.loads(data)
            if not x["pending"]:break
            time.sleep(.02)
        self.assertEqual(x["campaign"]["turn"],1)
        self.assertEqual(len(x["metrics"]),2)
        self.assertEqual(self.req("/api/campaigns/"+ident+"/turn","POST",{"kind":"fly","text":"Fly","expected_turn":1})[0],400)

    def test_http_click_roll_and_cancel(self):
        c=self.manager.create(setup_payload("live",M[:1]));ident=c["id"]
        self.manager.generate=lambda *a:(valid({"kind":"none","target":"","detail":""}),{})
        path="/api/campaigns/"+ident
        body={"kind":"investigate","text":"Look closely.","expected_turn":0,"manual_roll":True}
        self.assertEqual(self.req(path+"/turn","POST",body)[0],202)
        for _ in range(100):
            x=json.loads(self.req(path)[1])
            if x["pending"] and x["pending"]["phase"]=="awaiting_roll":break
            time.sleep(.02)
        p=x["pending"]
        self.assertEqual(p["phase"],"awaiting_roll")
        self.assertEqual(x["campaign"]["turn"],0)
        roll={"turn":1,"roll_id":p["roll_id"]}
        self.assertEqual(self.req(path+"/roll")[0],404)
        self.assertEqual(self.req(path+"/roll","POST",roll,{"Origin":"https://evil.example"})[0],403)
        self.assertEqual(self.req(path+"/cancel-roll","POST",roll)[0],200)
        for _ in range(100):
            if self.manager.pending is None:break
            time.sleep(.02)
        self.assertEqual(self.manager.store.get(ident)["turn"],0)
        self.assertEqual(self.req(path+"/roll","POST",roll)[0],400)

    def test_confirmed_campaign_deletion(self):
        c=self.manager.create(setup_payload(models=M[:1]));ident=c["id"]
        keep=self.manager.create(setup_payload(models=M[:1]));other=keep["id"]
        folder=Path(self.temp.name)/"art"/ident;folder.mkdir(parents=True)
        (folder/"world.png").write_bytes(b"fixture")
        other_folder=Path(self.temp.name)/"art"/other;other_folder.mkdir();(other_folder/"world.png").write_bytes(b"keep")
        for cid in (ident,other):
            self.manager.store.save_rating(cid,{"model":M[0],"turn":1})
            self.manager.store.save_memory_result(cid,{"model":M[0],"turn":1})
        path="/api/campaigns/"+ident
        self.assertEqual(self.req(path+"/delete")[0],404)
        self.assertEqual(self.req(path+"/delete","POST",{"confirm":False,"expected_turn":0})[0],400)
        self.assertEqual(self.req(path+"/delete","POST",{"confirm":True,"expected_turn":1})[0],400)
        self.assertEqual(self.req(path+"/delete","POST",{"confirm":True,"expected_turn":0},{"Origin":"https://evil.example"})[0],403)
        with self.manager.lock:self.manager.art_pending={"campaign":ident}
        self.assertEqual(self.req(path+"/delete","POST",{"confirm":True,"expected_turn":0})[0],400)
        with self.manager.lock:self.manager.art_pending=None
        self.assertTrue(folder.exists())
        self.assertEqual(self.req(path+"/delete","POST",{"confirm":True,"expected_turn":0})[0],200)
        self.assertFalse(folder.exists())
        self.assertEqual(self.req(path)[0],404)
        self.assertEqual(self.req(path+"/art/world")[0],404)
        self.assertEqual(self.manager.store.ratings(ident),[])
        self.assertEqual(self.manager.store.memory_results(ident),[])
        self.assertEqual(self.req(path+"/delete","POST",{"confirm":True,"expected_turn":0})[0],404)
        self.assertTrue(other_folder.exists())
        self.assertEqual(self.req("/api/campaigns/"+other)[0],200)
        self.assertEqual(len(self.manager.store.ratings(other)),1)

    def test_benchmark_campaign_protected(self):
        from dungeon.benchmark import build
        b=build({"models":M[:1],"suite":"quick","mode":"demo"})
        self.manager.store.create_benchmark(b)
        case=b["cases"][0]
        c=self.manager.create(setup_payload(models=M[:1]),benchmark_ref={"id":b["id"],"case":0,"campaign_id":case["campaign_id"]})
        ident=c["id"]
        self.assertEqual(self.req("/api/campaigns/"+ident+"/delete","POST",{"confirm":True,"expected_turn":0})[0],400)
        self.assertIsNotNone(self.manager.store.get(ident))
        self.assertTrue(next(x for x in self.manager.store.list() if x["id"]==ident)["benchmark"])

if __name__=="__main__":unittest.main()

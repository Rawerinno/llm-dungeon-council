import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from dungeon.art import ArtManager, parameters
from dungeon.campaigns import Manager
from dungeon.ollama import validate_intent
from dungeon.store import Store
from test_dungeon import M, setup_payload, fake_env
from test_world_art import PNG

class FreeActionTests(unittest.TestCase):
    def wait(self,condition):
        end=time.monotonic()+5
        while not condition():
            if time.monotonic()>end:self.fail("job timed out")
            time.sleep(.01)

    def test_auto_and_display(self):
        with tempfile.TemporaryDirectory() as d:
            raw="The lantern glows. The path is quiet. You see the door. This final sentence is preserved."
            captured=[]
            def generate(model,system,prompt,seed):
                captured.append(json.loads(prompt))
                return json.dumps({"narrative":raw,"choices":["Look very carefully around the entire ancient courtyard","Step back"],"event":{"kind":"none","target":"","detail":""}}),{}
            manager=Manager(Store(Path(d)/"db"),status=fake_env,generate=generate,classify=lambda *a:{"kind":"routine"})
            c=manager.create({**setup_payload("live",M[:1]),"narration":"concise"})
            manager.start(c["id"],{"kind":"auto","text":"I wave at the lantern.","expected_turn":0})
            self.wait(lambda:manager.pending is None)
            saved=manager.store.get(c["id"]);row=saved["branches"][M[0]]["history"][0]
            self.assertEqual(row["action"]["input_kind"],"auto")
            self.assertEqual(row["action"]["kind"],"routine")
            self.assertIsNone(row["mechanics"]["roll"])
            self.assertTrue(row["mechanics"]["success"])
            self.assertEqual(row["narrative"],raw)
            self.assertNotIn("final sentence",row["display_narrative"])
            self.assertLessEqual(len(row["choice_labels"][0].split()),6)
            self.assertEqual(captured[0]["narration_style"],"concise")
            manager.classify=lambda *a:{"kind":"auto"}
            manager.start(c["id"],{"kind":"auto","text":"I wait.","expected_turn":1})
            self.wait(lambda:manager.pending is None)
            self.assertEqual(manager.store.get(c["id"])["turn"],1)
            self.assertIn("interpret",manager.snapshot(c["id"])["last_error"])
        with self.assertRaises(ValueError):validate_intent({"kind":"buy","item_id":""})

    def test_paired_queue_and_distinct_prompts(self):
        with tempfile.TemporaryDirectory() as d:
            def generate(*args):
                return json.dumps({"narrative":"A blue flame appears.","choices":["Inspect the flame","Step back"],"event":{"kind":"none","target":"","detail":""}}),{}
            manager=Manager(Store(Path(d)/"db"),status=fake_env,generate=generate)
            config={"mode":"cinematic","turn_images":"pair","backend":"intel","quality":"turbo","background":True}
            c=manager.create({**setup_payload("live",M[:1]),"illustrations":config})
            ident=c["id"];started=threading.Event();release=threading.Event();calls=[]
            def gen(c,k):
                p=parameters(c,k);calls.append(p);started.set();release.wait(5);return PNG
            art=ArtManager(manager,gen)
            for i in range(3):
                manager.start(ident,{"kind":"rest","text":"I sit quietly.","expected_turn":i})
                self.wait(lambda:manager.pending is None and started.is_set())
            self.assertEqual(art.snapshot(ident)["queued"],["Turn 2 · Your action","Turn 2 · GM response","Turn 3 · Your action","Turn 3 · GM response"])
            release.set();self.wait(lambda:manager.art_pending is None)
            self.assertEqual(len(calls),6)
            self.assertIn("I sit quietly.",calls[0]["prompt"])
            self.assertNotIn("blue flame",calls[0]["prompt"])
            self.assertIn("blue flame",calls[1]["prompt"])
            self.assertNotIn("I sit quietly.",calls[1]["prompt"])
            self.assertNotEqual(calls[0]["seed"],calls[1]["seed"])
            self.assertEqual(art.event_image(ident,0,1,"action"),PNG)
            self.assertEqual(art.event_image(ident,0,1),PNG)

class ManualDiceTests(unittest.TestCase):
    def wait(self,condition):
        end=time.monotonic()+8
        while not condition():
            if time.monotonic()>end:self.fail("job timed out")
            time.sleep(.02)

    def test_predicts_before_click_but_no_state_or_art(self):
        from unittest.mock import patch
        from dungeon import engine
        with tempfile.TemporaryDirectory() as d:
            calls=[]
            def generate(*args):
                calls.append("narrate")
                return json.dumps({"narrative":"You see the bridge.","choices":["Cross the bridge","Turn back"],"event":{"kind":"none","target":"","detail":""}}),{}
            mgr=Manager(Store(Path(d)/"db"),status=fake_env,generate=generate,classify=lambda *a:{"kind":"investigate"})
            c=mgr.create(setup_payload("live",M[:1]));cid=c["id"]
            mgr.on_turn_saved=lambda *args:calls.append("art")
            payload={"kind":"auto","text":"Investigate the bridge.","expected_turn":0,"manual_roll":True}
            with patch.object(engine,"die",wraps=engine.die) as die:
                mgr.start(cid,payload)
                self.wait(lambda:bool(mgr.pending and mgr.pending.get("prediction")=="ready"))
                p=mgr.snapshot(cid)["pending"]
                self.assertEqual(p["action_text"],payload["text"])
                self.assertNotIn("roll",p)
                self.assertGreater(die.call_count,0)
                self.assertEqual(calls,["narrate"])
                self.assertEqual(mgr.store.get(cid)["branches"],c["branches"])
                self.assertNotIn("narrative",p)
                self.assertNotIn("mechanics",p)
                self.assertEqual(mgr.store.get(cid)["turn"],0)
                with self.assertRaises(ValueError):mgr.roll(cid,{"turn":1,"roll_id":"stale"})
                with self.assertRaises(ValueError):mgr.start(cid,payload)
                result=mgr.roll(cid,{"turn":1,"roll_id":p["roll_id"]})
                with self.assertRaises(ValueError):mgr.roll(cid,{"turn":1,"roll_id":p["roll_id"]})
                self.wait(lambda:mgr.pending is None)
                saved=mgr.store.get(cid);row=saved["branches"][M[0]]["history"][0]
                self.assertEqual(result["roll"],row["mechanics"]["roll"])
                self.assertEqual(row["action"]["roll_trigger"],"player")
                self.assertTrue(row["action"]["prediction_ready_before_click"])
                self.assertGreaterEqual(row["action"]["roll_wait_seconds"],row["action"]["prediction_seconds"])
                self.assertEqual(calls,["narrate","art"])

    def test_cancel_stale_nonce_and_no_roll_actions(self):
        with tempfile.TemporaryDirectory() as d:
            calls=[]
            def generate(*args):
                calls.append(True)
                return json.dumps({"narrative":"You rest.","choices":["Look around","Keep going"],"event":{"kind":"none","target":"","detail":""}}),{}
            mgr=Manager(Store(Path(d)/"db"),status=fake_env,generate=generate)
            c=mgr.create(setup_payload("live",M[:1]));cid=c["id"]
            payload={"kind":"investigate","text":"Investigate.","expected_turn":0,"manual_roll":True}
            mgr.start(cid,payload)
            self.wait(lambda:bool(mgr.pending and mgr.pending.get("prediction")=="ready"))
            p=mgr.snapshot(cid)["pending"]
            self.assertTrue(mgr.roll(cid,{"turn":1,"roll_id":p["roll_id"]},cancel=True)["cancelled"])
            self.wait(lambda:mgr.pending is None)
            self.assertEqual(mgr.store.get(cid)["turn"],0)
            self.assertEqual(calls,[True])
            mgr.start(cid,payload)
            self.wait(lambda:bool(mgr.pending and mgr.pending.get("prediction")=="ready"))
            second=mgr.snapshot(cid)["pending"]
            self.assertNotEqual(second["roll_id"],p["roll_id"])
            with self.assertRaises(ValueError):mgr.roll(cid,{"turn":1,"roll_id":p["roll_id"]})
            mgr.roll(cid,{"turn":1,"roll_id":second["roll_id"]},cancel=True)
            self.wait(lambda:mgr.pending is None)
            mgr.start(cid,{**payload,"kind":"rest","text":"Rest."})
            self.wait(lambda:mgr.pending is None)
            self.assertEqual(mgr.store.get(cid)["turn"],1)
            self.assertEqual(calls,[True,True,True])
            self.assertIsNone(mgr.store.get(cid)["branches"][M[0]]["history"][0]["mechanics"]["roll"])

    def test_early_roll_finishes_existing_fighter_request(self):
        from dungeon import fighter
        with tempfile.TemporaryDirectory() as d:
            entered=threading.Event();release=threading.Event();calls=[]
            def generate(model,system,prompt,seed):
                calls.append(json.loads(prompt))
                entered.set()
                if not release.wait(5):raise OSError("fixture timeout")
                return json.dumps({"narrative":"The door creaks.","choices":["Inspect door","Step back"],"event":{"kind":"none","target":"","detail":""}}),{}
            mgr=Manager(Store(Path(d)/"db"),status=fake_env,generate=generate)
            c=mgr.create({**setup_payload("live",M[:1]),"ruleset":fighter.RULES_VERSION});cid=c["id"]
            action={"kind":"check","text":"Force the door.","ability":"STR","skill":"Athletics","dc":15,"advantage":"advantage","expected_turn":0,"manual_roll":True}
            mgr.start(cid,action)
            try:
                self.assertTrue(entered.wait(5))
                p=mgr.snapshot(cid)["pending"]
                self.assertEqual(p["prediction"],"preparing")
                self.assertNotIn("roll",p)
                click=mgr.roll(cid,{"turn":1,"roll_id":p["roll_id"]})
                self.assertEqual(mgr.store.get(cid)["turn"],0)
            finally:release.set()
            self.wait(lambda:mgr.pending is None)
            row=mgr.store.get(cid)["branches"][M[0]]["history"][0]
            self.assertEqual(row["mechanics"]["roll"],click["roll"])
            self.assertEqual(len(row["mechanics"]["rolls"]),2)
            self.assertFalse(row["action"]["prediction_ready_before_click"])
            self.assertEqual(len(calls),1)

    def test_cancel_during_inference_discards_draft(self):
        with tempfile.TemporaryDirectory() as d:
            entered=threading.Event();release=threading.Event();art=[]
            def generate(*args):
                entered.set()
                if not release.wait(5):raise OSError("fixture timeout")
                return json.dumps({"narrative":"A clue appears.","choices":["Look","Leave"],"event":{"kind":"none","target":"","detail":""}}),{}
            mgr=Manager(Store(Path(d)/"db"),status=fake_env,generate=generate)
            c=mgr.create(setup_payload("live",M[:1]));cid=c["id"]
            mgr.on_turn_saved=lambda *args:art.append(True)
            action={"kind":"investigate","text":"Look closely.","expected_turn":0,"manual_roll":True}
            mgr.start(cid,action)
            try:
                self.assertTrue(entered.wait(5))
                p=mgr.snapshot(cid)["pending"]
                mgr.roll(cid,{"turn":1,"roll_id":p["roll_id"]},cancel=True)
                self.assertEqual(mgr.snapshot(cid)["pending"]["phase"],"cancelled")
                with self.assertRaises(ValueError):mgr.start(cid,action)
            finally:release.set()
            self.wait(lambda:mgr.pending is None)
            self.assertEqual(mgr.store.get(cid)["turn"],0)
            self.assertEqual(mgr.store.get(cid)["branches"],c["branches"])
            self.assertEqual(art,[])

    def test_gate_agrees_with_resolver(self):
        import copy
        from dungeon import advanced, combat
        from dungeon.campaigns import create, requires_roll
        c=create(setup_payload(models=M[:1]))
        normal=c["branches"][M[0]]["state"]
        foe={**copy.deepcopy(normal),"encounter":{"name":"Sentinel","description":"Armoured guardian","hp":6,"max_hp":6,"started_turn":0,"location":normal["location"]}}
        states=[normal,foe,{**copy.deepcopy(foe),"stamina":0},{**copy.deepcopy(normal),"status":"ended"}]
        for state in states:
            c["branches"][M[0]]["state"]=state
            for kind in advanced.ACTIONS:
                kwargs={"item_id":next(iter(advanced.EQUIPMENT))} if kind in advanced.TRADE else {}
                _,m=advanced.resolve(state,42,1,kind,**kwargs)
                self.assertEqual(requires_roll(c,{"kind":kind}),m["roll"] is not None,(kind,state["status"],bool(state["encounter"]),state["stamina"]))

if __name__=="__main__":unittest.main()

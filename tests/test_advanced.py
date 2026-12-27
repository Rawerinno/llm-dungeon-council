import json
import tempfile
import time
import unittest
from pathlib import Path
from dungeon import advanced, combat
from dungeon.campaigns import create, Manager
from dungeon.store import Store
from dungeon.memory import MemoryManager, question
from dungeon.art import ArtManager
from test_dungeon import M, setup_payload, fake_env, valid
from test_world_art import PNG

class AdvancedTests(unittest.TestCase):
    def setUp(self):
        self.c=create({**setup_payload("live"),"npc_name":"Ari","npc_description":"Keeper","illustrations":{"mode":"cinematic"}},fake_env())
        self.s=self.c["branches"][M[0]]["state"]
    def step(self,kind,item=None):
        self.s,out=advanced.resolve(self.s,42,self.s["turn"]+1,kind,item);return out
    def test_equipment_economy(self):
        self.assertTrue(self.step("buy","steel_sabre")["success"])
        self.assertEqual(self.s["coins"],4)
        self.assertTrue(self.step("equip","steel_sabre")["success"])
        self.assertFalse(self.step("sell","steel_sabre")["success"])
        self.assertTrue(self.step("sell","travel_blade")["success"])
        self.assertEqual(self.s["coins"],5)
        self.s["location"]="Remote forest"
        self.assertFalse(self.step("buy","ration")["success"])
    def test_npc_progress_routes_and_validation(self):
        name=self.s["npcs"][0]["name"]
        for _ in range(3):self.step("rest")
        self.assertEqual(self.s["npcs"][0]["goal_progress"],1)
        self.s,err=advanced.apply_event(self.s,{"allowed_events":["location"]},{"kind":"location","target":"","detail":"Forest"})
        self.assertIsNone(err);self.assertEqual(self.s["routes"][-1]["to"],"Forest")
        self.s,err=advanced.apply_event(self.s,{"allowed_events":["npc_move"]},{"kind":"npc_move","target":name,"detail":"Forest"})
        self.assertIsNone(err);self.assertEqual(self.s["npcs"][0]["location"],"Forest")
        self.s,err=advanced.apply_event(self.s,{"allowed_events":["npc_move"]},{"kind":"npc_move","target":name,"detail":"Unknown"})
        self.assertIsNotNone(err)
    def test_adaptive_and_fixed(self):
        self.s.update(level=5,hp=12);self.assertGreater(advanced.target(self.s),11)
        self.s["difficulty"]="fixed";self.assertEqual(advanced.target(self.s),11)
    def test_memory_anchor_and_relevance(self):
        advanced.record(self.s,"clue","Amber cipher")
        for i in range(30):
            self.s["turn"]+=1;advanced.record(self.s,"world_fact",f"Other fact {i}")
        got=advanced.retrieve(self.s,"What was the amber cipher?")
        self.assertLessEqual(len(got),12);self.assertIn("Amber cipher",[r["detail"] for r in got])
        self.assertEqual(got[0]["kind"],"start")
    def test_live_turn_cinematic_and_memory_job(self):
        with tempfile.TemporaryDirectory() as d:
            manager=Manager(Store(Path(d)/"campaigns.sqlite3"),status=fake_env,generate=lambda *args:(valid({"kind":"none","target":"","detail":""}),{}))
            c=manager.create({**setup_payload("live"),"npc_name":"Ari","npc_description":"Keeper","illustrations":{"mode":"cinematic"}})
            ident=c["id"];calls=[]
            def generator(c,kind):calls.append(kind);return PNG
            art=ArtManager(manager,generator)
            manager.start(ident,{"kind":"rest","text":"Rest beside the lantern","expected_turn":0})
            deadline=time.monotonic()+5
            while manager.pending or manager.art_pending:
                if time.monotonic()>deadline:self.fail("job timed out")
                time.sleep(.01)
            self.assertEqual(len(art.snapshot(ident)["events"]),len(c["models"]))
            mm=MemoryManager(manager,respond=lambda model,q,ctx,seed:ctx[0]["detail"])
            mm.start(ident)
            while manager.memory_pending:
                if time.monotonic()>deadline:self.fail("memory timed out")
                time.sleep(.01)
            result=mm.snapshot(ident)["results"]
            self.assertEqual(len(result),len(c["models"]))
            self.assertTrue(all(r["exact_match"] for r in result))

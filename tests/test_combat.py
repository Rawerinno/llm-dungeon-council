import json
import tempfile
import time
import unittest
from pathlib import Path
from dungeon import combat, engine, world
from dungeon.campaigns import Manager, create, run_branch
from dungeon.store import Store
from test_dungeon import setup_payload, fake_env, M, valid

class CombatTests(unittest.TestCase):
    def setUp(self):
        c=create({**setup_payload(),"seed":1})
        self.state=c["branches"][M[0]]["state"]
    def enter(self,s):
        x,m=combat.resolve(s,1,s["turn"]+1,"challenge")
        event={"kind":"encounter","target":"Gate Sentinel","detail":"An armoured guardian."}
        x,error=combat.apply_event(x,m,event)
        self.assertIsNone(error);return x
    def test_combat_progression_and_stamina(self):
        s=self.enter(self.state);self.assertEqual(s["encounter"]["hp"],6)
        self.assertEqual(self.state["encounter"],None)
        before=s["hp"]
        x,m=combat.resolve(s,1,s["turn"]+1,"investigate")
        self.assertIn("Encounter active",m["summary"]);self.assertEqual(x["hp"],before)
        s=x
        seed=next(i for i in range(100) if engine.die(i,s["turn"]+1)+2>=11)
        s,m=combat.resolve(s,seed,s["turn"]+1,"fight")
        self.assertEqual(s["stamina"],2);self.assertEqual(s["encounter"]["hp"],2)
        seed=next(i for i in range(100) if engine.die(i,s["turn"]+1)+2>=11)
        s,m=combat.resolve(s,seed,s["turn"]+1,"fight")
        self.assertIsNone(s["encounter"]);self.assertEqual(s["xp"],2)
        self.assertEqual(len(s["defeated"]),1)
        s["xp"]=3
        self.assertIn("Level 2",combat.advance(s,2))
        self.assertEqual(s["max_hp"],14)
    def test_heal_guard_flee_and_rejections(self):
        s=self.enter(self.state);s["hp"]=6;s["stamina"]=0
        x,m=combat.resolve(s,1,2,"fight");self.assertIn("No stamina",m["summary"])
        s,m=combat.resolve(x,1,3,"guard");self.assertEqual(s["stamina"],1)
        hp=s["hp"];s,m=combat.resolve(s,1,4,"heal");self.assertEqual(s["hp"],min(hp+4,s["max_hp"])-1);self.assertEqual(s["healing_draughts"],0)
        same,error=combat.apply_event(s,{"allowed_events":["encounter"]},{"kind":"encounter","target":"Another","detail":"No"})
        self.assertIsNotNone(error);self.assertEqual(s,same)
        seed=next(i for i in range(100) if engine.die(i,s["turn"]+1)+1>=11)
        s,m=combat.resolve(s,seed,s["turn"]+1,"flee");self.assertIsNone(s["encounter"])
        s,m=combat.resolve(s,1,s["turn"]+1,"fight");self.assertIn("No active encounter",m["summary"])
    def test_demo_and_legacy_rules(self):
        c=create({**setup_payload(),"seed":1})
        r=run_branch(c,M[0],{"kind":"challenge","text":"Face the guardian"})
        self.assertEqual(r["status"],"ok");self.assertEqual(r["accepted_event"]["kind"],"encounter")
        c["rules"]=world.RULES_VERSION
        c["branches"][M[0]]["state"]=world.initial_state("Gate",c["character"],c["starting_world"])
        r=run_branch(c,M[0],{"kind":"rest","text":"Rest"})
        self.assertEqual(r["status"],"ok");self.assertNotIn("stamina",r["state"])
    def test_encounter_schema(self):
        raw=valid({"kind":"encounter","target":"Guard","detail":"Watchful sentinel"})
        self.assertEqual(combat.parse_output(raw)["event"]["target"],"Guard")
        with self.assertRaises(ValueError):combat.parse_output(valid({"kind":"encounter","target":"","detail":"Guard"}))
        with self.assertRaises(ValueError):world.parse_output(raw)
    def test_quest_completion_awards_experience_once(self):
        s=self.state;title=s["quests"][0]["title"]
        for i in range(3):
            s,error=combat.apply_event(s,{"allowed_events":["quest_progress"]},{"kind":"quest_progress","target":title,"detail":str(i)})
            self.assertIsNone(error)
        self.assertEqual(s["xp"],2)
        x,error=combat.apply_event(s,{"allowed_events":["quest_progress"]},{"kind":"quest_progress","target":title,"detail":"new"})
        self.assertIsNotNone(error);self.assertEqual(x["xp"],2)

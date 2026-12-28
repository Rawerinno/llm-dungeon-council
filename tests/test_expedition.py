import copy
import json
import tempfile
import time
import unittest
from unittest.mock import patch
from dungeon import campaigns, engine, expedition, fighter
from dungeon.store import Store

class ExpeditionTests(unittest.TestCase):
    def setUp(self):
        self.payload={"title":"Duskbound","scenario":"Explore the glassward gate.","location":"Gate","models":list(engine.MODELS),
                      "ruleset":expedition.RULES_VERSION,"mode":"live","seed":42,"concurrency":2,"illustrations":{"mode":"performance"}}
        self.env={"available":True,"models":{m:{"installed":True} for m in engine.MODELS}}
        self.c=campaigns.create(self.payload,self.env)
        self.model=self.c["models"][0]
        self.s=self.c["branches"][self.model]["state"]

    def action(self,kind,**extra):return {"kind":kind,"text":kind,**extra}
    def resolve(self,kind,**extra):
        self.s,m=expedition.resolve(self.s,42,self.s["turn"]+1,kind,self.action(kind,**extra));return m
    def battle(self):
        with patch.object(engine,"die",return_value=20):self.resolve("initiative",foe_name="Raider")
        return self.s["expedition"]["battle"]

    def test_six_models_one_canonical_branch(self):
        self.assertEqual(len(self.c["council"]),6);self.assertEqual(len(self.c["branches"]),1)
        self.assertEqual(len({m["role"] for m in self.c["council"]}),6)
        with self.assertRaisesRegex(ValueError,"all six"):campaigns.create({**self.payload,"models":[self.model]},self.env)
        self.assertEqual(len(self.s["expedition"]["party"]),2)

    def test_movement_wall_occupancy_and_budget(self):
        b=self.battle();self.assertEqual(len(b["units"]),5)
        self.assertFalse(self.resolve("step",x=1,y=1)["success"])
        for x in (2,3,4):self.assertTrue(self.resolve("step",x=x,y=2)["success"])
        self.assertEqual(self.s["expedition"]["battle"]["movement"],0)
        self.assertFalse(self.resolve("step",x=5,y=2)["success"])
        self.assertTrue(self.resolve("end_round")["success"])
        if self.s["expedition"]["battle"]:self.assertEqual(self.s["expedition"]["battle"]["movement"],3)

    def test_attack_range_and_action_budget(self):
        self.battle()
        self.assertFalse(self.resolve("attack",target_id="foe1")["success"])
        for x in (2,3,4):self.resolve("step",x=x,y=2)
        with patch.object(engine,"die",return_value=20):
            self.assertTrue(self.resolve("shoot",target_id="foe1")["success"])
        self.assertEqual(self.s["expedition"]["battle"]["action"],0)
        self.assertFalse(self.resolve("dodge")["success"])

    def test_progression_and_rest(self):
        b=self.battle()
        for u in expedition.enemies(b):u["hp"]=0
        self.s["expedition"]["xp"]=80
        self.resolve("end_round")
        self.assertIsNone(self.s["expedition"]["battle"])
        self.assertEqual(self.s["expedition"]["level"],2)
        self.assertEqual(self.s["max_hp"],19)
        self.assertEqual(self.s["expedition"]["coins"],30)
        self.s["expedition"]["party"][0]["hp"]=0
        self.resolve("long_rest")
        self.assertEqual(self.s["expedition"]["party"][0]["hp"],16)

    def test_advice_validation_and_director(self):
        calls=[]
        def generate(model,system,prompt,seed):
            data=json.loads(prompt);calls.append((model,data))
            if data.get("council_advisor"):
                if model==list(engine.MODELS)[1]:raise OSError()
                return json.dumps({"advice":"Keep the party together."}),{}
            self.assertEqual(len(data["council_advice"]),4)
            return json.dumps({"narrative":"The party braces for danger.","choices":["Advance","Guard"],"event":{"kind":"none","target":"","detail":""}}),{}
        row=campaigns.run_branch(self.c,self.model,self.action("initiative",foe_name="Raider"),generate)
        self.assertEqual(len(calls),6);self.assertEqual(calls[-1][0],self.model)
        self.assertEqual(len(row["council_advice"]),5)
        self.assertEqual(row["council_advice"][0]["status"],"unavailable")
        self.assertEqual(row["status"],"ok")
        self.assertIsNone(self.s["expedition"]["battle"])

    def test_prediction_not_committed_before_roll(self):
        calls=[]
        def generate(model,system,prompt,seed):
            data=json.loads(prompt);calls.append(model)
            if data.get("council_advisor"):return json.dumps({"advice":"Stay together."}),{}
            return json.dumps({"narrative":"The party braces.","choices":["Advance","Guard"],"event":{"kind":"none","target":"","detail":""}}),{}
        with tempfile.TemporaryDirectory() as d:
            manager=campaigns.Manager(Store(d+"/test.sqlite3"),generate=generate,status=lambda:self.env)
            c=manager.create(self.payload)
            manager.start(c["id"],{"kind":"initiative","text":"Fight","foe_name":"Raider","manual_roll":True,"expected_turn":0})
            for _ in range(300):
                snap=manager.snapshot(c["id"])
                if snap["pending"] and snap["pending"].get("prediction")=="ready":break
                time.sleep(.01)
            self.assertEqual(snap["pending"].get("prediction"),"ready");self.assertEqual(len(calls),6)
            self.assertEqual(snap["campaign"]["turn"],0)
            self.assertIsNone(snap["campaign"]["branches"][self.model]["state"]["expedition"]["battle"])
            manager.roll(c["id"],{"roll_id":snap["pending"]["roll_id"],"turn":1})
            for _ in range(300):
                snap=manager.snapshot(c["id"])
                if snap["campaign"]["turn"]==1:break
                time.sleep(.01)
            self.assertEqual(snap["campaign"]["turn"],1);self.assertEqual(len(calls),6)
            self.assertIsNotNone(snap["campaign"]["branches"][self.model]["state"]["expedition"]["battle"])

if __name__=="__main__":unittest.main()

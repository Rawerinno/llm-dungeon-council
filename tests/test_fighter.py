"""SRD subset regression tests; deterministic dice are independently checked."""
import json
import tempfile
import time
import unittest
from unittest.mock import patch
from dungeon import campaigns, engine, fighter, ollama
from dungeon.store import Store

MODEL=next(iter(engine.MODELS))

class FighterTests(unittest.TestCase):
    def setUp(self):
        self.hero=fighter.character({})
        self.s=fighter.initial_state("Gate",self.hero,{"places":["Gate"],"npcs":[],"quests":[],"world_facts":[]})
    def resolve(self,kind,seed=42,**fields):
        self.s,m=fighter.resolve(self.s,seed,self.s["turn"]+1,kind,{"kind":kind,"text":kind,**fields})
        return m
    def fight(self,weapon="longsword"):
        self.s["weapon"]=weapon;self.s["ac"]=fighter.WEAPONS[weapon]["ac"]
        self.s["encounter"]={"name":"Raider","description":"An opponent","hp":30,"max_hp":30,"ac":13,"attack_bonus":3,"initiative":12,"round":1,"vex":False}
    def test_build(self):
        self.assertEqual(self.hero["scores"],dict(zip(fighter.ABILITIES,[17,13,15,8,12,10])))
        self.assertEqual(self.hero["attributes"],dict(zip(fighter.ABILITIES,[3,1,2,-1,1,0])))
        self.assertEqual((self.s["hp"],self.s["ac"],self.s["second_wind"],self.s["hit_dice"]),(14,19,2,1))
        self.assertEqual(self.hero["saving_throws"],["STR","CON"])
    def test_proficiency_and_nat_20_not_auto_check_success(self):
        with patch.object(engine,"die",return_value=20):
            m=self.resolve("check",skill="Athletics",dc=30)
        self.assertEqual(m["modifier"],5);self.assertEqual(m["total"],25);self.assertFalse(m["success"])
        with patch.object(engine,"die",return_value=1):
            m=self.resolve("check",skill="Athletics",dc=5)
        self.assertTrue(m["success"])
        m=self.resolve("check",skill="Persuasion",dc=15)
        self.assertEqual(m["modifier"],0)
        m=self.resolve("save",ability="CON",dc=15)
        self.assertEqual(m["modifier"],4)
        m=self.resolve("save",ability="WIS",dc=15)
        self.assertEqual(m["modifier"],1)
    def test_advantage(self):
        for mode,expected in [("advantage",18),("disadvantage",4)]:
            with patch.object(engine,"die",return_value=4),patch.object(fighter,"rng",return_value=18):
                m=self.resolve("check",ability="STR",dc=15,advantage=mode)
            self.assertEqual((m["roll"],m["selected_roll"],m["total"]),(4,expected,expected+3))
    def test_initiative_and_attack_block(self):
        self.assertFalse(self.resolve("attack")["success"])
        with patch.object(engine,"die",return_value=20),patch.object(fighter,"rng",return_value=1):
            m=self.resolve("initiative",foe_name="Watchman")
        self.assertTrue(m["player_first"]);self.assertEqual(self.s["encounter"]["name"],"Watchman")
        self.assertEqual(self.s["encounter"]["hp"],11)
        self.assertFalse(self.resolve("short_rest")["success"])
    def test_attack_crit_sap_and_savage(self):
        self.fight()
        with patch.object(engine,"die",return_value=20):
            m=self.resolve("attack")
        self.assertTrue(m["critical"])
        self.assertEqual(len(m["damage_dice"]),2)
        self.assertEqual(m["damage"],max(sum(m["damage_dice"]),sum(m["savage_attacker_dice"]))+3)
        self.assertEqual(len(m["enemy_attack"]["rolls"]),2)
        self.assertEqual(self.s["encounter"]["hp"],30-m["damage"])
    def test_graze_nat1_and_two_handed_ac(self):
        self.assertTrue(self.resolve("prepare",weapon="greatsword")["success"])
        self.assertEqual(self.s["ac"],17)
        self.fight("greatsword")
        with patch.object(engine,"die",return_value=1):
            m=self.resolve("attack")
        self.assertFalse(m["success"]);self.assertEqual(m["damage"],3)
    def test_vex_advantage_cancels(self):
        self.fight("shortsword")
        with patch.object(engine,"die",return_value=15):
            self.resolve("attack")
            self.assertTrue(self.s["encounter"]["vex"])
            m=self.resolve("attack",advantage="disadvantage")
        self.assertEqual(m["advantage"],"normal")
    def test_second_wind_rest(self):
        self.s["hp"]=2
        with patch.object(fighter,"rng",return_value=5):
            self.resolve("second_wind")
        self.assertEqual((self.s["hp"],self.s["second_wind"]),(8,1))
        with patch.object(fighter,"rng",return_value=3):
            self.resolve("short_rest")
        self.assertEqual((self.s["hp"],self.s["hit_dice"],self.s["second_wind"]),(13,0,2))
        self.resolve("long_rest")
        self.assertEqual((self.s["hp"],self.s["hit_dice"],self.s["second_wind"]),(14,1,2))
        self.assertFalse(self.resolve("long_rest")["success"])
    def test_death_saves(self):
        self.s["hp"]=0
        with patch.object(engine,"die",return_value=1): self.resolve("death_save")
        self.assertEqual(self.s["death_failures"],2)
        with patch.object(engine,"die",return_value=20): self.resolve("death_save")
        self.assertEqual((self.s["hp"],self.s["death_failures"]),(1,0))
        self.s["hp"]=0
        with patch.object(engine,"die",return_value=10):
            for _ in range(3):self.resolve("death_save")
        self.assertTrue(self.s["stable"]);self.assertFalse(fighter.requires_roll(self.s,{"kind":"death_save"}))
    def test_validate_bad_actions(self):
        for fields in [{"kind":"check","dc":True},{"kind":"check","skill":"magic"},{"kind":"prepare","weapon":"rocket"},{"kind":"attack","second_wind":5}]:
            with self.assertRaises(ValueError):fighter.validate_action({"text":"test",**fields})
    def test_campaign_rules_and_engine_response(self):
        c=campaigns.create({"title":"Test","location":"Gate","scenario":"A gate.","models":[MODEL],"ruleset":fighter.RULES_VERSION,"narration":"concise"})
        self.assertEqual(c["rules"],fighter.RULES_VERSION)
        action=fighter.validate_action({"kind":"check","text":"I lift the gate","skill":"Athletics","dc":10})
        self.assertTrue(campaigns.requires_roll(c,action))
        r=campaigns.run_branch(c,MODEL,action)
        self.assertEqual(r["mechanics"]["roll"],engine.die(c["seed"],1));self.assertEqual(r["status"],"ok")
        self.assertEqual(r["state"]["turn"],1)
    def test_ollama_schema(self):
        c=campaigns.create({"title":"Test","location":"Gate","scenario":"A gate.","models":[MODEL],"ruleset":fighter.RULES_VERSION})
        value={"kind":"check","ability":"STR","skill":"Athletics","dc":15,"advantage":"normal","foe_name":"","weapon":"longsword","second_wind":False}
        with patch.object(ollama,"request",return_value={"message":{"content":json.dumps(value)}}) as req:
            result=ollama.classify_action(MODEL,c,"Lift the gate",42)
        self.assertEqual(result["skill"],"Athletics");self.assertEqual(req.call_args.args[1]["format"],ollama.FIGHTER_INTENT)

if __name__=="__main__":unittest.main()

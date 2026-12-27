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

if __name__=="__main__":unittest.main()

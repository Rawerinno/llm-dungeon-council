"""Model-decided storyboard tests, including malformed plans and progressive saves."""
import copy
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from dungeon import cinematic, ollama
from dungeon.art import ArtManager, parameters, visual_context, image_prompt
from dungeon.campaigns import Manager, create, run_branch
from dungeon.server import EVENT_ART
from dungeon.store import Store
from test_dungeon import M, setup_payload, fake_env
from test_world_art import PNG

SHOTS = [
    {"caption": "Approach the goblin", "description": "A scout approaches a goblin holding a coin pouch."},
    {"caption": "Discuss the offer", "description": "The scout and goblin talk face to face."},
    {"caption": "A tense silence", "description": "Close shot of the goblin considering the offer."},
    {"caption": "A final gesture", "description": "The scout waits while the goblin gestures toward the path."},
    {"caption": "The scout listens", "description": "Over-the-shoulder view of the scout listening to the goblin."},
    {"caption": "The meeting ends", "description": "Wide shot of both figures standing on the woodland path."},
]
ABSENT = object()

def payload():
    return {**setup_payload("live", M[:1]), "narration":"concise",
            "illustrations":{"mode":"cinematic","backend":"intel","quality":"turbo",
                             "background":True,"reuse":True,"turn_images":"adaptive"}}

def reply(plan=ABSENT, event=None):
    row = {"narrative":"The goblin listens. You wait for an answer.",
           "choices":["Ask about the pouch","Wait quietly"],
           "event":event or {"kind":"none","target":"","detail":""}}
    if plan is not ABSENT:
        row["image_plan"] = plan
    return json.dumps(row), {}

class CinematicTests(unittest.TestCase):
    def wait(self, condition):
        until=time.monotonic()+5
        while not condition():
            if time.monotonic()>until:self.fail("Job timed out")
            time.sleep(.01)

    def test_schema_counts_and_output_budget(self):
        c=create(payload(),fake_env())
        seen=[]
        def request(path, body):
            seen.append(body)
            return {"message":{"content":reply(SHOTS)[0]},"done_reason":"stop"}
        with patch.object(ollama,"request",side_effect=request):
            row=run_branch(c,M[0],{"kind":"talk","text":"I approach a goblin."})
        self.assertEqual(row["status"],"ok")
        self.assertEqual(row["image_plan"],SHOTS)
        self.assertEqual(row["image_plan_source"],"model")
        self.assertEqual(row["output_token_limit"],1536)
        self.assertEqual(c["inference_settings"]["output_tokens"],1536)
        props=seen[0]["format"]["properties"]
        self.assertEqual(props["image_plan"]["maxItems"],6)
        self.assertEqual(props["image_plan"]["minItems"],0)
        self.assertIn("image_plan",seen[0]["format"]["required"])
        self.assertEqual(props["narrative"]["maxLength"],300)
        self.assertEqual(props["choices"]["items"]["maxLength"],48)
        self.assertEqual(seen[0]["options"]["num_predict"],1536)
        self.assertIn("chronological order",seen[0]["messages"][0]["content"])
        self.assertIn("3–4 for exploration",seen[0]["messages"][0]["content"])
        self.assertIn("4–6 for complex",seen[0]["messages"][0]["content"])
        self.assertIn("without inventing new events",seen[0]["messages"][0]["content"])
        self.assertEqual(json.loads(seen[0]["messages"][1]["content"])["image_plan"],True)

    def test_plans_optional_and_bounded_without_breaking_narrative(self):
        c=create(payload(),fake_env())
        action={"kind":"talk","text":"Negotiate."}
        for plan in ([], SHOTS[:1], SHOTS[:2], SHOTS[:4], SHOTS):
            row=run_branch(c,M[0],action,lambda *a:reply(plan))
            self.assertEqual(row["image_plan"],plan)
            self.assertEqual(row["image_plan_source"],"model")
        for plan in (ABSENT, None, 3, SHOTS+[SHOTS[0]], [SHOTS[0]]*2,
                     [{"caption":"x","description":"y"*221}], [{"caption":"x","description":"y","evil":"z"}]):
            row=run_branch(c,M[0],action,lambda *a:reply(plan))
            self.assertEqual(row["status"],"ok")
            self.assertEqual(row["image_plan_source"],"fallback")
            self.assertEqual(len(row["image_plan"]),1)
            cinematic.validate_plan(row["image_plan"])
        c["illustrations"]["mode"]="performance"
        c["illustrations"]["auto_events"]=False
        row=run_branch(c,M[0],action,lambda *a:reply())
        self.assertNotIn("image_plan",row)
        self.assertEqual(row["output_token_limit"],480)
        c=create(payload(),fake_env())
        row=run_branch(c,M[0],{"kind":"rest","text":"Rest"},
                       lambda *a:reply(SHOTS,{"kind":"location","target":"","detail":"Castle"}))
        self.assertEqual(row["status"],"rule_violation")
        self.assertEqual(row["image_plan"],[])

    def test_progressive_save_and_queued_order(self):
        with tempfile.TemporaryDirectory() as d:
            plans=iter([SHOTS[:2], [], SHOTS])
            calls=[]
            first_saved=threading.Event()
            release=threading.Event()
            def gen(c,k):
                event=c["_illustrated_event"]
                calls.append((event["turn"], event["shot"], parameters(c,k)))
                if event["turn"]==1 and event["shot"]==2:
                    first_saved.set()
                    if not release.wait(5):raise OSError("test timeout")
                return PNG
            mgr=Manager(Store(Path(d)/"db"),status=fake_env,generate=lambda *a:reply(next(plans)))
            art=ArtManager(mgr,gen)
            c=mgr.create(payload());ident=c["id"]
            try:
                mgr.start(ident,{"kind":"talk","text":"Negotiate.","expected_turn":0})
                self.assertTrue(first_saved.wait(5))
                self.assertEqual(len(art.events(ident)),1)
                self.assertEqual(art.event_image(ident,0,1,"shot-1"),PNG)
                self.assertIsNone(art.event_image(ident,0,1,"shot-2"))
                self.assertEqual(art.snapshot(ident)["pending"]["completed"],1)
                for turn in (1,2):
                    mgr.start(ident,{"kind":"rest","text":"Rest.","expected_turn":turn})
                    self.wait(lambda:mgr.pending is None)
                queued=art.snapshot(ident)["queued"]
                self.assertEqual(len(queued),6)
                self.assertTrue(all(label.startswith("Turn 3") for label in queued))
            finally:
                release.set()
            self.wait(lambda:mgr.art_pending is None)
            self.assertEqual([(t,i) for t,i,_ in calls],[(1,1),(1,2),(3,1),(3,2),(3,3),(3,4),(3,5),(3,6)])
            self.assertEqual(len({p["seed"] for _,_,p in calls}),8)
            self.assertIn(SHOTS[0]["description"],calls[0][2]["prompt"])
            self.assertNotIn(SHOTS[1]["description"],calls[0][2]["prompt"])
            self.assertEqual(art.event_image(ident,0,3,"shot-6"),PNG)
            self.assertIsNone(art.event_image(ident,0,3,"shot-7"))
            self.assertIsNone(EVENT_ART.fullmatch(f"/api/campaigns/{ident}/art/event/0/3/shot-7"))
            self.assertIsNotNone(EVENT_ART.fullmatch(f"/api/campaigns/{ident}/art/event/0/3/shot-6"))
            for turn in (1,2,3):
                with self.assertRaises(ValueError):art.start_event(ident,M[0],turn)
            clone=ArtManager(mgr)
            self.assertEqual(len(clone.events(ident)),8)
            self.assertEqual(clone.event_image(ident,0,3,"shot-6"),PNG)

    def test_historical_visual_continuity(self):
        params={**payload(),"character_name":"Sable","appearance":"Silver raincoat, amber spectacles",
                "location":"Old bridge","npc_name":"Iven","npc_description":"Older watchkeeper wearing a red cap"}
        c=create(params,fake_env());model=M[0]
        shot={"caption":"Iven at the bridge","description":"Sable and Iven speak on the Old bridge."}
        later_shot={"caption":"At the ruined gate","description":"A distant view of the Ruined gate."}
        r=run_branch(c,model,{"kind":"travel","text":"Cross the bridge"},lambda *a:reply([shot,later_shot]))
        r["state"]["location"]="Ruined gate";r["state"]["clock"]=3
        r["state"]["npcs"].append({"name":"Unrelated","description":"Blue robe","location":"Ruined gate"})
        future=copy.deepcopy(r);future["turn"]=2;future["state"]["location"]="Future castle"
        future["state"]["clock"]=9
        future["state"]["npcs"][0]["description"]="Changed description in a future turn"
        c["turn"]=2;c["branches"][model]["state"]=future["state"]
        c["branches"][model]["history"]=[r,future]
        ctx=visual_context(c,model,1,shot)
        self.assertEqual(ctx["hero_name"],"Sable")
        self.assertEqual(ctx["hero_appearance"],"Silver raincoat, amber spectacles")
        self.assertEqual(ctx["characters"],[{"name":"Iven","description":"Older watchkeeper wearing a red cap"}])
        self.assertEqual(ctx["place"],"Old bridge")
        self.assertEqual(ctx["world_time"],"dawn to daylight")
        self.assertEqual(visual_context(c,model,1,later_shot)["place"],"Ruined gate")
        self.assertEqual(visual_context(c,model,1,later_shot)["characters"],[])
        with tempfile.TemporaryDirectory() as d:
            art=ArtManager(Manager(Store(Path(d)/"db"),status=fake_env),lambda c,k:PNG)
            tasks=art._tasks(c,model,1,all_turns=True)
            self.assertEqual(tasks[0]["visual_context"],ctx)
            first=image_prompt({**c,"_illustrated_event":tasks[0]},"world")
            second=image_prompt({**c,"_illustrated_event":tasks[1]},"world")
            self.assertIn("Silver raincoat, amber spectacles",first)
            self.assertIn("Silver raincoat, amber spectacles",second)
            self.assertIn("red cap",first)
            self.assertNotIn("red cap",second)
            self.assertNotIn("Blue robe",first)
            self.assertNotIn("Future castle",first)
            self.assertNotIn("Changed description",first)
            self.assertLess(first.index(shot["description"]),first.index("Setting:"))
            self.assertIn("Ruined gate",second)

    def test_retry_only_missing_shots(self):
        with tempfile.TemporaryDirectory() as d:
            mgr=Manager(Store(Path(d)/"db"),status=fake_env,generate=lambda *a:reply(SHOTS[:2]))
            c=mgr.create(payload());ident=c["id"];calls=[]
            def gen(c,k):
                shot=c["_illustrated_event"]["shot"];calls.append(shot)
                if shot==2 and calls.count(2)==1:raise OSError("fixture failure")
                return PNG
            art=ArtManager(mgr,gen)
            mgr.start(ident,{"kind":"talk","text":"Talk.","expected_turn":0})
            self.wait(lambda:mgr.pending is None and mgr.art_pending is None)
            self.assertEqual(len(art.events(ident)),1)
            self.assertIsNotNone(art.snapshot(ident)["error"])
            art.start_event(ident,M[0],1)
            self.wait(lambda:mgr.art_pending is None)
            self.assertEqual(calls,[1,2,2])
            self.assertEqual(len(art.events(ident)),2)
            self.assertIsNone(art.snapshot(ident)["error"])

if __name__=="__main__":unittest.main()

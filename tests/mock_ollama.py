"""Loopback HTTP fixture used exclusively in CI smoke tests; never packaged."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from dungeon.engine import MODELS

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def reply(self,value):
        raw=json.dumps(value).encode()
        self.send_response(200);self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(raw)));self.end_headers();self.wfile.write(raw)
    def do_GET(self):
        if self.path=="/api/version":return self.reply({"version":"ci-fixture"})
        if self.path=="/api/tags":return self.reply({"models":[{"name":m,"digest":"fixture"} for m in MODELS]})
        self.send_error(404)
    def do_POST(self):
        if self.path!="/api/chat":return self.send_error(404)
        b=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        props=b.get("format",{}).get("properties",{})
        prompt=json.loads(b["messages"][-1]["content"])
        if "kind" in props and "item_id" in props:
            text=prompt["player_action"].lower()
            kind="rest" if "rest" in text else "travel" if "cross" in text or "travel" in text else "routine" if "wave" in text else "talk" if "goblin" in text else "investigate"
            content={"kind":kind,"item_id":""}
        elif "kind" in props and "ability" in props:
            text=prompt["player_action"].lower()
            kind="initiative" if "fight" in text else "attack" if "attack" in text else "short_rest" if "rest" in text else "check"
            content={"kind":kind,"ability":"STR","skill":"Athletics","dc":10,"advantage":"normal","foe_name":"Test raider","weapon":"longsword","second_wind":False}
        elif "advice" in props:
            content={"advice":"Keep the next choice grounded in the party’s immediate situation."}
        elif "answer" in props:
            content={"answer":prompt["memory"][0]["detail"]}
        elif "world" in props:
            content={"world":"A cinematic fantasy world.","portrait":"A cinematic portrait."}
        else:
            action=prompt["player_action"]; outcome=prompt["resolved_outcome"]
            event={"kind":"none","target":"","detail":""}
            if action["kind"]=="travel" and "location" in outcome["allowed_events"]:
                event={"kind":"location","target":"","detail":"Nearby passage"}
            content={"narrative":"The lantern casts a warm glow." if prompt.get("narration_style")=="concise" else "The lantern casts a warm glow. "+outcome["summary"],
                     "choices":["Look around","Continue carefully"],"event":event}
            if "image_plan" in props:
                content["image_plan"] = [] if action["kind"] in ("rest","routine") else [
                    {"caption":"Approach the goblin","description":"The adventurer approaches a goblin holding a coin pouch."},
                    {"caption":"Discuss the offer","description":"The goblin and adventurer discuss the offer face to face."},
                    {"caption":"A wary look","description":"Close-up of the goblin considering the adventurer's request."},
                    {"caption":"The adventurer waits","description":"Over-the-shoulder view of the adventurer waiting for a reply."},
                    {"caption":"A map on display","description":"The goblin holds up a map for the adventurer."},
                    {"caption":"The meeting ends","description":"Wide view of the pair on the woodland path."}
                ] if "goblin" in action["text"].lower() else [
                    {"caption":"Lantern glow","description":"The adventurer stands beside a warmly glowing lantern."}
                ]
        self.reply({"message":{"content":json.dumps(content)},"done_reason":"stop","prompt_eval_count":200,"eval_count":50})

if __name__=="__main__":
    ThreadingHTTPServer(("127.0.0.1",11434),Handler).serve_forever()


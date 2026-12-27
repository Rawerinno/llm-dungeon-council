import base64
import http.client
import importlib.util
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from http.server import ThreadingHTTPServer
from dungeon.art import ArtManager, parameters, settings
from dungeon.campaigns import Manager
from dungeon.store import Store
from test_dungeon import M, setup_payload, fake_env, valid
from test_world_art import PNG

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("intel_image_server",ROOT/"web"/"intel_image_server.py")
companion=importlib.util.module_from_spec(spec);spec.loader.exec_module(companion)

class IntelArtTests(unittest.TestCase):
    def wait(self,condition):
        end=time.monotonic()+5
        while not condition():
            if time.monotonic()>end:self.fail("job timed out")
            time.sleep(.01)

    def test_setup_embeds_exact_service(self):
        script=(ROOT/"web"/"Intel-Image-Setup.cmd").read_text()
        # the last base64 chunk can be shorter
        chunks=[line[len(">>server.b64 echo "):] for line in script.splitlines() if line.startswith(">>server.b64 echo ")]
        self.assertEqual(base64.b64decode("".join(chunks)), (ROOT/"web"/"intel_image_server.py").read_bytes().replace(b"\r\n",b"\n"))

    def test_profiles_and_legacy(self):
        for profile,size,steps in [("ultra",384,2),("turbo",512,4),("cinematic",640,8)]:
            config=settings({"illustrations":{"backend":"intel","quality":profile}})
            c={"seed":1,"scenario":"Ancient temple","illustrations":config}
            p=parameters(c,"world")
            self.assertEqual((p["width"],p["height"],p["steps"]),(size,size,steps))
        with self.assertRaises(ValueError):settings({"illustrations":{"backend":"webui","quality":"turbo"}})
        self.assertFalse(settings({})["background"])

    def test_companion_http(self):
        class Fake:
            device="GPU";pipe=None
            started=threading.Event();release=threading.Event()
            def image(self,prompt,size,steps,seed,progress):
                self.pipe=True;self.args=(prompt,size,steps,seed)
                progress.phase("compiling","GPU")
                progress.phase("denoising","GPU")
                progress.callback(0,steps,None)
                self.started.set();self.release.wait(5)
                for i in range(1,steps):progress.callback(i,steps,None)
                return PNG
        f=Fake();server=ThreadingHTTPServer(("127.0.0.1",0),companion.handler_for(f))
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        def request(path,p=None):
            h=http.client.HTTPConnection("127.0.0.1",server.server_address[1])
            h.request("GET" if p is None else "POST",path,body=None if p is None else json.dumps(p),headers={"Content-Type":"application/json"})
            r=h.getresponse();value=json.loads(r.read());h.close();return r.status,value
        self.assertEqual(request("/health")[1]["device"],"GPU")
        self.assertEqual(request("/health")[1]["protocol"],2)
        body={"prompt":"A forest","width":512,"height":512,"steps":4,"seed":42,"request_id":"a"*32}
        result=[]
        thread=threading.Thread(target=lambda:result.append(request("/generate",body)),daemon=True)
        thread.start()
        self.assertTrue(f.started.wait(5))
        try:
            progress=request("/progress")[1]["progress"]
            self.assertEqual((progress["request_id"],progress["phase"],progress["step"],progress["steps"]),("a"*32,"denoising",1,4))
            self.assertIsNotNone(progress["eta_seconds"])
            self.assertEqual(request("/generate",{**body,"request_id":"b"*32})[0],409)
        finally:
            f.release.set();thread.join(5)
        self.assertEqual(base64.b64decode(result[0][1]["images"][0]),PNG)
        self.assertEqual(request("/progress")[1]["progress"]["phase"],"completed")
        self.assertEqual(f.args,("A forest",512,4,42))
        self.assertEqual(request("/generate",{**body,"steps":100})[0],400)

    def test_background_focus_coalescing(self):
        with tempfile.TemporaryDirectory() as d:
            manager=Manager(Store(Path(d)/"campaigns.sqlite3"),status=fake_env,generate=lambda *a:(valid({"kind":"none","target":"","detail":""}),{}))
            cfg={"mode":"cinematic","backend":"intel","quality":"turbo","scope":"focus","background":True,"reuse":False}
            c=manager.create({**setup_payload("live"),"illustrations":cfg})
            ident=c["id"];started=threading.Event();release=threading.Event();seen=[]
            def image(c,k):
                event=c["_illustrated_event"];seen.append((event["model"],event["turn"]))
                started.set();release.wait(5);return PNG
            art=ArtManager(manager,image)
            manager.start(ident,{"kind":"rest","text":"Rest","expected_turn":0,"art_model":M[1]})
            self.wait(lambda:started.is_set() and manager.pending is None)
            snapshot=art.snapshot(ident)
            self.assertFalse(snapshot["blocking"])
            self.assertEqual(snapshot["pending"]["step_total"],4)
            self.assertIn("Turn 1",snapshot["pending"]["current_label"])
            for i in (1,2):
                manager.start(ident,{"kind":"rest","text":"Rest","expected_turn":i,"art_model":M[1]})
                self.wait(lambda:manager.pending is None)
            self.assertEqual(art.snapshot(ident)["queued"],[f"Turn 3 · {M[1]}"])
            release.set();self.wait(lambda:manager.art_pending is None)
            self.assertEqual(seen,[(M[1],1),(M[1],3)])
            self.assertEqual(manager.store.get(ident)["turn"],3)

if __name__=="__main__":unittest.main()

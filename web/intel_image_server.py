"""Optional local image companion for Dungeon Council. Run using its own Python venv."""
from __future__ import annotations
import argparse
import base64
import io
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

MODEL = "OpenVINO/LCM_Dreamshaper_v7-fp16-ov"
PORT = 7861
PROFILES = {(384, 2), (512, 4), (640, 8)}

class Generator:
    def __init__(self, path, device="AUTO"):
        import openvino as ov
        self.path = path
        devices = ov.Core().available_devices
        self.device = ("GPU" if any(d == "GPU" or d.startswith("GPU.") for d in devices) else "CPU") if device == "AUTO" else device
        self.allow_fallback = device == "AUTO"
        self.pipe = None
        self.lock = threading.Lock()
        print("OpenVINO available devices:", ", ".join(devices), flush=True)
        print("Selected device:", self.device, flush=True)

    def image(self, prompt, size, steps, seed):
        import openvino_genai as genai
        from PIL import Image
        with self.lock:
            if self.pipe is None:
                try:
                    self.pipe = genai.Text2ImagePipeline(str(self.path), self.device)
                except Exception:
                    if not self.allow_fallback or self.device != "GPU": raise
                    print("GPU compilation failed; falling back to CPU.", flush=True)
                    self.device = "CPU"
                    self.pipe = genai.Text2ImagePipeline(str(self.path), "CPU")
            image = self.pipe.generate(prompt, width=size, height=size,
                                       num_inference_steps=steps, rng_seed=seed,
                                       num_images_per_prompt=1, guidance_scale=8.0)
            out = io.BytesIO()
            Image.fromarray(image.data[0]).save(out, format="PNG")
            return out.getvalue()

def handler_for(generator):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_): pass
        def reply(self, code, body):
            data=json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(data)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.end_headers()
            try: self.wfile.write(data)
            except (OSError,ConnectionError): pass
        def allowed(self):
            port=self.server.server_address[1]
            return self.headers.get("Host") in (f"127.0.0.1:{port}",f"localhost:{port}") and not self.headers.get("Origin")
        def do_GET(self):
            if not self.allowed(): return self.reply(403,{"error":"Loopback only."})
            if self.path!="/health": return self.reply(404,{"error":"Not found."})
            self.reply(200,{"app":"dungeon-openvino","ready":True,"model":MODEL,
                            "device":generator.device,"loaded":generator.pipe is not None})
        def do_POST(self):
            if not self.allowed(): return self.reply(403,{"error":"Loopback only."})
            if self.path!="/generate": return self.reply(404,{"error":"Not found."})
            if self.headers.get("Transfer-Encoding") or self.headers.get("Content-Type","").split(";")[0]!="application/json":
                return self.reply(400,{"error":"JSON required."})
            try:
                n=int(self.headers.get("Content-Length","0"))
                if not 0<n<=32768: raise ValueError()
                p=json.loads(self.rfile.read(n))
                prompt=p["prompt"]; size=p["width"]; steps=p["steps"]; seed=p["seed"]
                if not isinstance(prompt,str) or not 1<=len(prompt)<=10000 or type(size) is not int or type(steps) is not int or (size,steps) not in PROFILES or p["height"]!=size or type(seed) is not int or not 0<=seed<=2**31-1:
                    raise ValueError()
            except (ValueError,TypeError,KeyError):
                return self.reply(400,{"error":"Unsupported image request."})
            try:
                data=generator.image(prompt,size,steps,seed)
                return self.reply(200,{"images":[base64.b64encode(data).decode()],"device":generator.device})
            except Exception as exc:
                print("Image generation failed:", type(exc).__name__, str(exc), flush=True)
                return self.reply(500,{"error":"OpenVINO generation failed. See the image service console."})
    return Handler

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install",action="store_true",help="Explicitly download the open model once.")
    parser.add_argument("--device",choices=("AUTO","GPU","CPU"),default="AUTO")
    args=parser.parse_args()
    root=Path(__file__).resolve().parent
    model=root/"model"
    ready=root/"model-ready.txt"
    if args.install and not ready.is_file():
        from huggingface_hub import snapshot_download
        print("Downloading Intel-converted LCM model. This may download several GB.",flush=True)
        snapshot_download(MODEL,local_dir=str(model),allow_patterns=["*.json","*.xml","*.bin","*.txt","*.model","*.safetensors"])
        if not (model/"model_index.json").is_file(): raise RuntimeError("Model download incomplete.")
        ready.write_text(MODEL,encoding="utf-8")
    if not ready.is_file() or not (model/"model_index.json").is_file():
        raise RuntimeError("Run the setup helper once before starting the image service.")
    generator=Generator(model,args.device)
    server=ThreadingHTTPServer(("127.0.0.1",PORT),handler_for(generator))
    print("Dungeon Intel image API: http://127.0.0.1:7861",flush=True)
    print("First image compiles the model; subsequent requests reuse it.",flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()

if __name__=="__main__": main()

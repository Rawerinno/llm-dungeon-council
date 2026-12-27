"""Optional local image companion for Dungeon Council. Run using its own Python venv."""
from __future__ import annotations
import argparse
import base64
import ctypes
import io
import json
import os
import subprocess
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

MODEL = "OpenVINO/LCM_Dreamshaper_v7-fp16-ov"
PORT = 7861
PROFILES = {(384, 2), (512, 4), (640, 8)}
PROTOCOL = 2


def memory_usage():
    """System RAM, from Windows' native memory status API. No extra packages."""
    if os.name == "nt":
        try:
            class MemoryStatus(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
                    (name, ctypes.c_ulonglong) for name in
                    ("total", "available", "page_total", "page_available", "virtual_total", "virtual_available", "extended_available")]
            mem = MemoryStatus()
            mem.length = ctypes.sizeof(mem)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)):
                return {"ram_percent": mem.load, "ram_used_gib": round((mem.total-mem.available)/2**30, 2),
                        "ram_total_gib": round(mem.total/2**30, 2)}
        except (AttributeError, OSError, ValueError):
            pass
    return {}


def gpu_usage():
    """Windows GPU performance counters: busiest engine of this service process."""
    if os.name != "nt":
        return None
    # CIM's class/property names are language-independent. No user text is passed.
    command = (
        "$ErrorActionPreference='Stop'; "
        "$rows=Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUEngine "
        f"| Where-Object {{$_.Name -like 'pid_{os.getpid()}_*'}}; "
        "if ($rows) { ($rows | Measure-Object -Property UtilizationPercentage -Maximum).Maximum } else { 'unavailable' }"
    )
    try:
        result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
                                capture_output=True, text=True, timeout=5, check=True,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        value = float(result.stdout.strip())
        return min(100, max(0, round(value, 1))) if 0 <= value <= 100 else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


class Progress:
    """One running request; callbacks update counters without blocking inference."""
    def __init__(self):
        self.lock = threading.Lock()
        self.state = None
        self.gpu = None
        self.gpu_at = None
        self.wake = threading.Event()
        if os.name == "nt":
            threading.Thread(target=self.sample, daemon=True).start()

    def sample(self):
        while True:
            self.wake.wait()
            with self.lock:
                ident = self.state["request_id"] if self.state and self.state["active"] else None
                if ident is None:
                    self.wake.clear()
                    continue
            value = gpu_usage()
            with self.lock:
                if self.state and self.state["active"] and self.state["request_id"] == ident:
                    self.gpu, self.gpu_at = value, time.monotonic()
            time.sleep(3)

    def begin(self, ident, steps, device):
        with self.lock:
            if self.state and self.state["active"]:
                return False
            now = time.monotonic()
            self.state = {"request_id": ident, "active": True, "phase": "preparing", "step": 0,
                          "steps": steps, "device": device, "started": now, "denoise_started": None,
                          "eta_seconds": None}
            self.gpu, self.gpu_at = None, None
            self.wake.set()
            return True

    def phase(self, phase, device=None):
        with self.lock:
            self.state["phase"] = phase
            if device is not None:
                self.state["device"] = device
            if phase == "denoising":
                self.state["denoise_started"] = time.monotonic()

    def callback(self, step, num_steps, latent):
        with self.lock:
            s = self.state
            done = min(int(num_steps), int(step)+1)
            s["step"], s["steps"] = done, int(num_steps)
            elapsed = time.monotonic() - (s["denoise_started"] or s["started"])
            s["eta_seconds"] = round(elapsed / done * (num_steps-done), 1) if 0 < done < num_steps else None
            s["phase"] = "denoising" if done < num_steps else "finalizing"
        return False

    def finish(self, success):
        with self.lock:
            self.state.update(active=False, phase="completed" if success else "failed",
                              finished=time.monotonic(), eta_seconds=None)
            self.wake.clear()

    def snapshot(self):
        with self.lock:
            if not self.state:
                return None
            s = dict(self.state)
            now = time.monotonic()
            gpu = self.gpu if self.gpu_at is not None and now-self.gpu_at < 12 else None
            age = round(now-self.gpu_at, 1) if gpu is not None else None
        elapsed = round(s.get("finished", now)-s.pop("started"), 1)
        s.pop("denoise_started", None)
        s.pop("finished", None)
        return {**s, "elapsed_seconds": elapsed, "gpu_percent": gpu,
                "gpu_sample_age_seconds": age, **memory_usage()}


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

    def image(self, prompt, size, steps, seed, progress):
        import openvino_genai as genai
        from PIL import Image
        with self.lock:
            if self.pipe is None:
                progress.phase("compiling", self.device)
                try:
                    self.pipe = genai.Text2ImagePipeline(str(self.path), self.device)
                except Exception:
                    if not self.allow_fallback or self.device != "GPU": raise
                    print("GPU compilation failed; falling back to CPU.", flush=True)
                    self.device = "CPU"
                    progress.phase("compiling", self.device)
                    self.pipe = genai.Text2ImagePipeline(str(self.path), "CPU")
            progress.phase("denoising", self.device)
            image = self.pipe.generate(prompt, width=size, height=size,
                                       num_inference_steps=steps, rng_seed=seed,
                                       num_images_per_prompt=1, guidance_scale=8.0,
                                       callback=progress.callback)
            progress.phase("finalizing", self.device)
            out = io.BytesIO()
            Image.fromarray(image.data[0]).save(out, format="PNG")
            return out.getvalue()


def handler_for(generator):
    progress = Progress()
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
            if self.path == "/progress":
                return self.reply(200, {"protocol": PROTOCOL, "progress": progress.snapshot()})
            if self.path!="/health": return self.reply(404,{"error":"Not found."})
            self.reply(200,{"app":"dungeon-openvino","ready":True,"model":MODEL,
                            "protocol":PROTOCOL,"device":generator.device,"loaded":generator.pipe is not None})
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
                ident=p.get("request_id", uuid.uuid4().hex)
                if not isinstance(ident,str) or len(ident)!=32 or any(x not in "0123456789abcdef" for x in ident):
                    raise ValueError()
                if not isinstance(prompt,str) or not 1<=len(prompt)<=10000 or type(size) is not int or type(steps) is not int or (size,steps) not in PROFILES or p["height"]!=size or type(seed) is not int or not 0<=seed<=2**31-1:
                    raise ValueError()
            except (ValueError,TypeError,KeyError,AttributeError):
                return self.reply(400,{"error":"Unsupported image request."})
            if not progress.begin(ident,steps,generator.device):
                return self.reply(409,{"error":"Another image is already generating."})
            try:
                data=generator.image(prompt,size,steps,seed,progress)
            except Exception as exc:
                progress.finish(False)
                print("Image generation failed:", type(exc).__name__, str(exc), flush=True)
                return self.reply(500,{"error":"OpenVINO generation failed. See the image service console."})
            progress.finish(True)
            return self.reply(200,{"images":[base64.b64encode(data).decode()],"device":generator.device})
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
    print("Live progress enabled. First image compiles the model; subsequent requests reuse it.",flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()


if __name__=="__main__": main()

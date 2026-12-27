"""Optional scenario-specific image generation through a local SD WebUI API."""
from __future__ import annotations
import base64
import binascii
import json
import struct
import threading
import uuid
import urllib.request
from pathlib import Path
from . import engine, ollama, world

BASE = "http://127.0.0.1:7860"
MAX_IMAGE = 8 * 1024 * 1024
MAX_REPLY = 12 * 1024 * 1024
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), ollama.NoRedirect())

def image_prompt(campaign, kind):
    hero = campaign.get("character", world.character({}))
    common = "Original realistic cinematic roleplaying game artwork, grounded believable lighting, no text, no logo, non-graphic imagery. "
    if kind == "world":
        return common + "Wide landscape establishing shot. Scenario: " + campaign["scenario"]
    return common + ("Vertical portrait of the player character, an adult fictional adventurer. "
                     f"Name: {hero['name']}. Archetype: {hero['archetype']}. Appearance: {hero['appearance']}. "
                     "Setting: " + campaign["scenario"])

def validate_png(data):
    if not isinstance(data, bytes) or not 33 <= len(data) <= MAX_IMAGE or data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        raise ValueError("Generator must return a PNG image (maximum 8 MiB).")
    width, height = struct.unpack(">II", data[16:24])
    if not 1 <= width <= 4096 or not 1 <= height <= 4096:
        raise ValueError("Generated image dimensions exceed limits.")
    return data

def generate(campaign, kind):
    if kind not in ("world", "portrait"):
        raise ValueError("Unknown illustration type.")
    width, height = (1024, 576) if kind == "world" else (512, 768)
    payload = {"prompt": image_prompt(campaign, kind), "negative_prompt": "text, watermark, logo, graphic gore, explicit content",
               "width": width, "height": height, "steps": 20, "cfg_scale": 7,
               "seed": campaign["seed"] + (1 if kind == "portrait" else 0),
               "batch_size": 1, "n_iter": 1, "send_images": True, "save_images": False}
    req = urllib.request.Request(BASE + "/sdapi/v1/txt2img", json.dumps(payload).encode(),
                                 {"Content-Type": "application/json"})
    with OPENER.open(req, timeout=600) as response:
        raw = response.read(MAX_REPLY + 1)
    if len(raw) > MAX_REPLY:
        raise ValueError("Image service response exceeded its limit.")
    result = engine.strict_loads(raw)
    images = result.get("images") if isinstance(result, dict) else None
    if not isinstance(images, list) or not images or not isinstance(images[0], str):
        raise ValueError("Image service returned no image.")
    encoded = images[0]
    if encoded.startswith("data:image/png;base64,"):
        encoded = encoded.split(",", 1)[1]
    try:
        data = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("Invalid image encoding.") from exc
    return validate_png(data)

class ArtManager:
    """One optional image job, coordinated with the shared turn lock."""
    def __init__(self, manager, generator=generate):
        self.manager = manager
        self.generator = generator
        self.root = manager.store.path.parent / "art"
        self.errors = {}
    def manifest(self, ident):
        path = self.root / ident / "current.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            generation = data["generation"]
            if not isinstance(generation, str) or len(generation) != 32 or any(c not in "0123456789abcdef" for c in generation):
                return None
            folder = path.parent / generation
            if (folder / "world.png").is_file() and (folder / "portrait.png").is_file():
                return data
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return None
    def snapshot(self, ident):
        with self.manager.lock:
            pending = self.manager.art_pending
            own = dict(pending) if pending and pending["campaign"] == ident else None
            error = self.errors.get(ident)
        manifest = self.manifest(ident)
        return {"source": "local-generated" if manifest else "preset",
                "manifest": manifest, "pending": own, "error": error}
    def image(self, ident, kind):
        if kind not in ("world", "portrait"):
            return None
        manifest = self.manifest(ident)
        if not manifest:
            return None
        try:
            path = self.root / ident / manifest["generation"] / (kind + ".png")
            with path.open("rb") as f:
                return validate_png(f.read(MAX_IMAGE + 1))
        except (OSError, ValueError):
            return None
    def start(self, ident):
        with self.manager.lock:
            if self.manager.pending or self.manager.art_pending:
                raise ValueError("Wait for the current model or image job to finish.")
            campaign = self.manager.store.get(ident)
            if campaign is None:
                raise LookupError("Campaign not found.")
            self.errors.pop(ident, None)
            self.manager.art_pending = {"campaign": ident, "phase": "world"}
            threading.Thread(target=self._run, args=(campaign,), daemon=True).start()
    def _run(self, campaign):
        ident = campaign["id"]
        try:
            scene = validate_png(self.generator(campaign, "world"))
            with self.manager.lock:
                self.manager.art_pending["phase"] = "portrait"
            portrait = validate_png(self.generator(campaign, "portrait"))
            folder = self.root / ident
            generation = uuid.uuid4().hex
            output = folder / generation
            output.mkdir(parents=True, exist_ok=False)
            (output / "world.png").write_bytes(scene)
            (output / "portrait.png").write_bytes(portrait)
            manifest = {"generation": generation, "provider": "local-sd-webui", "world_seed": campaign["seed"],
                        "portrait_seed": campaign["seed"] + 1, "world_size": list(struct.unpack(">II", scene[16:24])), "portrait_size": list(struct.unpack(">II", portrait[16:24]))}
            tmp = folder / "current.tmp"
            tmp.write_text(json.dumps(manifest), encoding="utf-8")
            tmp.replace(folder / "current.json")
        except OSError:
            with self.manager.lock:
                self.errors[ident] = "Local image service unavailable or generation failed. Start Stable Diffusion WebUI with --api on port 7860, then retry."
        except (ValueError, KeyError, TypeError, RecursionError):
            with self.manager.lock:
                self.errors[ident] = "The local image service returned an invalid image. Check its settings and use PNG output."
        except Exception:
            with self.manager.lock:
                self.errors[ident] = "Illustration generation could not finish. Previous artwork was preserved."
        finally:
            with self.manager.lock:
                self.manager.art_pending = None

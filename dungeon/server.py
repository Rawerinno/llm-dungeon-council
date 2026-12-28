"""Loopback HTTP workbench. Start with python -m dungeon.server."""
from __future__ import annotations
import argparse
import json
import re
import shutil
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from . import __version__, engine, ollama, world, combat, advanced, research, cinematic, fighter, expedition
from .art import ArtManager, settings as illustration_settings
from .memory import MemoryManager
from .benchmark import BenchmarkManager, catalog as benchmark_catalog
from .campaigns import Manager
from .store import Store

ROOT = Path(__file__).resolve().parents[1]
ASSETS = {"/": ("index.html", "text/html; charset=utf-8"),
          "/app.js": ("app.js", "application/javascript; charset=utf-8"),
          "/Image-Setup.cmd": ("Image-Setup.cmd", "application/octet-stream"),
          "/Intel-Image-Setup.cmd": ("Intel-Image-Setup.cmd", "application/octet-stream"),
          "/style.css": ("style.css", "text/css; charset=utf-8")}
CAMPAIGN = re.compile(r"^/api/campaigns/([0-9a-f]{32})(/turn|/delete|/roll|/cancel-roll)?$")
ART = re.compile(r"^/api/campaigns/([0-9a-f]{32})/art(?:/(world|portrait|event|stop|settings))?$")
BENCHMARK = re.compile(r"^/api/benchmarks/([0-9a-f]{32})(?:/(pause|resume|report.csv))?$")
MEMORY = re.compile(r"^/api/campaigns/([0-9a-f]{32})/memory$")
RESEARCH = re.compile(r"^/api/campaigns/([0-9a-f]{32})/(review|research|research.csv)$")
EVENT_ART = re.compile(r"^/api/campaigns/([0-9a-f]{32})/art/event/([0-5])/([1-9][0-9]{0,2})(?:/(action|shot-[1-6]))?$")

def handler_for(manager, status=ollama.status, launch_token=None, art_generator=None, art_probe=None, allow_fixtures=False, memory_respond=None):
    art = ArtManager(manager, art_generator, probe=art_probe) if art_generator else ArtManager(manager, probe=art_probe)
    bench = BenchmarkManager(manager)
    mem = MemoryManager(manager,memory_respond) if memory_respond else MemoryManager(manager)
    def live_payload(payload):
        if not isinstance(payload,dict):raise ValueError("Expected object.")
        if not allow_fixtures and payload.get("mode","live")!="live":raise ValueError("Simulated mode was removed. Use local Ollama.")
        return {"mode":"live",**payload}
    def require_live_campaign(ident):
        c=manager.store.get(ident)
        if c is None:raise LookupError("Campaign not found.")
        if not allow_fixtures and c["mode"]!="live":raise ValueError("Archived simulated campaigns are read-only.")
    class Handler(BaseHTTPRequestHandler):
        server_version = "DungeonCouncil/" + __version__
        def log_message(self, fmt, *args):
            # Avoid logging API payloads.
            return
        def respond(self, code, body, content_type="application/json; charset=utf-8"):
            if not isinstance(body, bytes):
                body = json.dumps(body, ensure_ascii=False, allow_nan=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; object-src 'none'; frame-ancestors 'none'; form-action 'none'; base-uri 'none'")
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass
        def error(self, code, message):
            self.respond(code, {"error": message})
        def allowed(self):
            port = self.server.server_address[1]
            hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
            if port == 80:
                hosts |= {"127.0.0.1", "localhost"}
            if len(self.headers.get_all("Host", [])) != 1 or self.headers.get("Host") not in hosts:
                self.error(403, "Use the local loopback address.")
                return False
            origins = self.headers.get_all("Origin", [])
            if len(origins) > 1 or (origins and origins[0] not in {"http://" + h for h in hosts}):
                self.error(403, "Cross-origin requests are not allowed.")
                return False
            return True
        def read_body(self):
            sizes = self.headers.get_all("Content-Length", [])
            if len(sizes) != 1 or not sizes[0].isdigit() or self.headers.get("Transfer-Encoding"):
                raise ValueError("A valid Content-Length is required.")
            length = int(sizes[0])
            if not 1 <= length <= 32_768:
                raise ValueError("Request body must be 1–32768 bytes.")
            if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
                raise ValueError("Content-Type must be application/json.")
            try:
                return engine.strict_loads(self.rfile.read(length).decode("utf-8"))
            except UnicodeError as exc:
                raise ValueError("Invalid UTF-8.") from exc
        def do_GET(self):
            if not self.allowed():
                return
            path = urlsplit(self.path).path
            if path in ASSETS:
                name, mime = ASSETS[path]
                return self.respond(200, (ROOT / "web" / name).read_bytes(), mime)
            if path == "/api/launcher-health" and launch_token is not None:
                return self.respond(200, {"app": "llm-dungeon-council", "token": launch_token})
            if path == "/api/status":
                return self.respond(200, {"version": __version__, "catalog": engine.MODELS,
                                          "ollama": status(), "rules": fighter.RULES_VERSION,"fighter_scenarios":fighter.SCENARIOS,"expedition_scenarios":expedition.SCENARIOS,"expedition_roles":expedition.ROLES,"fighter_character":fighter.character({}),"fighter_skills":fighter.SKILLS,"fighter_weapons":fighter.WEAPONS,"equipment":advanced.EQUIPMENT, "archetypes": world.ARCHETYPES, "default_character": world.character({}), "default_quest": world.DEFAULT_QUEST,
                                          "default_scenario": engine.DEFAULT_SCENARIO,
                                          "default_title": engine.DEFAULT_TITLE, "default_location": engine.DEFAULT_LOCATION})
            if path == "/api/benchmark-suites":
                return self.respond(200,benchmark_catalog())
            if path == "/api/benchmarks":
                return self.respond(200,{"benchmarks":bench.list()})
            if match := BENCHMARK.fullmatch(path):
                if match.group(2) in (None,"report.csv"):
                    b=bench.snapshot(match.group(1))
                    if b is None:return self.error(404,"Benchmark not found.")
                    if match.group(2)=="report.csv":return self.respond(200,bench.csv(b),"text/csv; charset=utf-8")
                    return self.respond(200,b)
            if path == "/api/art/status":
                backend=parse_qs(urlsplit(self.path).query).get("backend",["webui"])[0]
                if backend not in ("intel","webui"):return self.error(400,"Unknown image engine.")
                return self.respond(200, art.check(backend))
            if match := EVENT_ART.fullmatch(path):
                if manager.store.get(match.group(1)) is None:return self.error(404,"Campaign not found.")
                data = art.event_image(match.group(1), int(match.group(2)), int(match.group(3)), match.group(4) or "outcome")
                if data is not None:
                    return self.respond(200, data, "image/png")
                return self.error(404, "Artwork not found.")
            if path == "/api/campaigns":
                return self.respond(200, {"campaigns": manager.store.list()})
            if match := ART.fullmatch(path):
                if match.group(2):
                    if manager.store.get(match.group(1)) is None:return self.error(404,"Campaign not found.")
                    data = art.image(match.group(1), match.group(2))
                    if data is not None:
                        return self.respond(200, data, "image/png")
                return self.error(404, "Artwork not found.")
            if match := MEMORY.fullmatch(path):
                if manager.store.get(match.group(1)) is None:return self.error(404,"Campaign not found.")
                return self.respond(200,mem.snapshot(match.group(1)))
            if match := RESEARCH.fullmatch(path):
                c = manager.store.get(match.group(1))
                if c is None:
                    return self.error(404, "Campaign not found.")
                ratings = manager.store.ratings(c["id"])
                if match.group(2) == "research.csv":
                    return self.respond(200, research.to_csv(c,ratings), "text/csv; charset=utf-8")
                if match.group(2) == "research":
                    return self.respond(200, {"summary":research.summary(c,ratings),"ratings":ratings})
                try:
                    turn = int(parse_qs(urlsplit(self.path).query).get("turn",["0"])[0])
                    return self.respond(200, research.review(c,turn,ratings))
                except (ValueError,TypeError):
                    return self.error(400,"Choose a completed turn.")
            if match := CAMPAIGN.fullmatch(path):
                if not match.group(2):
                    snapshot = manager.snapshot(match.group(1))
                    if snapshot is not None:
                        snapshot["art"] = art.snapshot(match.group(1))
                        snapshot["memory"] = mem.snapshot(match.group(1))
                        return self.respond(200, snapshot)
            self.error(404, "Not found.")
        def do_POST(self):
            if not self.allowed():
                return
            path = urlsplit(self.path).path
            try:
                if path == "/api/benchmarks":
                    return self.respond(202,{"id":bench.create(live_payload(self.read_body()))})
                if match := BENCHMARK.fullmatch(path):
                    if match.group(2) in ("pause","resume"):
                        self.read_body()
                        if match.group(2)=="resume" and not allow_fixtures:
                            previous=manager.store.get_benchmark(match.group(1))
                            if previous and previous["mode"]!="live":raise ValueError("Archived simulated benchmarks cannot resume.")
                        (bench.stop if match.group(2)=="pause" else bench.resume)(match.group(1))
                        return self.respond(202,{"status":"accepted"})
                if path == "/api/campaigns":
                    payload=live_payload(self.read_body())
                    if not allow_fixtures and "illustrations" not in payload:payload["illustrations"]={"mode":"cinematic","backend":"intel","quality":"turbo","scope":"focus","background":True,"reuse":False,"refine":False,"turn_images":"adaptive"}
                    campaign = manager.create(payload)
                    if campaign["illustrations"]["auto_start"]:
                        art.start(campaign["id"], automatic=True)
                    return self.respond(201, {"campaign": campaign})
                if match := ART.fullmatch(path):
                    if match.group(2) in (None, "event", "stop", "settings"):
                        require_live_campaign(match.group(1))
                        payload = self.read_body()
                        if not isinstance(payload, dict):
                            raise ValueError("Expected illustration request object.")
                        if match.group(2) == "settings":
                            with manager.lock:
                                if manager.pending or manager.art_pending or manager.batch_owner or manager.memory_pending:raise ValueError("Wait for the current job.")
                                c=manager.store.get(match.group(1))
                                if c is None:raise LookupError("Campaign not found.")
                                c["illustrations"]=illustration_settings({"illustrations":payload})
                                c.setdefault("inference_settings",{})["output_tokens"]=cinematic.output_limit(c.get("narration")=="concise", cinematic.enabled(c))
                                manager.store.save(c,c["turn"])
                            return self.respond(200,{"saved":True})
                        if match.group(2) == "event":
                            art.start_event(match.group(1), payload.get("model"), payload.get("turn"))
                        elif match.group(2) == "stop":
                            art.stop(match.group(1))
                        else:
                            art.start(match.group(1))
                        return self.respond(202, {"status": "stopping" if match.group(2) == "stop" else "generating"})
                if match := MEMORY.fullmatch(path):
                    self.read_body();mem.start(match.group(1));return self.respond(202,{"status":"running"})
                if match := RESEARCH.fullmatch(path):
                    if match.group(2) == "review":
                        payload=self.read_body()
                        with manager.lock:
                            c = manager.store.get(match.group(1))
                            if c is None:
                                return self.error(404,"Campaign not found.")
                            rating = research.validate_rating(c,payload)
                            manager.store.save_rating(c["id"],rating)
                        return self.respond(200,{"saved":True})
                if match := CAMPAIGN.fullmatch(path):
                    if match.group(2)=="/delete":
                        payload=self.read_body()
                        if not isinstance(payload,dict) or payload.get("confirm") is not True:
                            raise ValueError("Confirm permanent deletion first.")
                        ident=match.group(1)
                        with manager.lock:
                            if manager.pending or manager.art_pending or manager.batch_owner or manager.memory_pending:
                                raise ValueError("Wait for the current model, image or benchmark job before deleting a campaign.")
                            manager.store.delete_campaign(ident,payload.get("expected_turn"))
                            manager.last_errors.pop(ident,None)
                            art.errors.pop(ident,None)
                            # No image worker can run while the lock is held. Only
                            # the exact validated campaign directory is affected.
                            target=art.root / ident
                            try:
                                if target.is_symlink():target.unlink()
                                elif target.exists():shutil.rmtree(target)
                                warning=None
                            except OSError:
                                warning="Campaign deleted, but some local image files could not be removed."
                        return self.respond(200,{"deleted":True,"warning":warning})
                    if match.group(2) in ("/roll","/cancel-roll"):
                        require_live_campaign(match.group(1))
                        result=manager.roll(match.group(1),self.read_body(),cancel=match.group(2)=="/cancel-roll")
                        return self.respond(200,result)
                    if match.group(2)=="/turn":
                        require_live_campaign(match.group(1))
                        return self.respond(202, {"pending": manager.start(match.group(1), self.read_body())})
                self.error(404, "Not found.")
            except (ValueError, RecursionError) as exc:
                self.error(400, str(exc))
            except LookupError as exc:
                self.error(404, str(exc))
    return Handler

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--data", type=Path, default=ROOT / "data" / "campaigns.sqlite3")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Port must be 1–65535.")
    manager = Manager(Store(args.data))
    server = ThreadingHTTPServer(("127.0.0.1", args.port), handler_for(manager))
    print(f"LLM Dungeon Council {__version__} — http://127.0.0.1:{args.port}", flush=True)
    print("Press Ctrl+C to stop. Completed turns are stored locally.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()

if __name__ == "__main__":
    main()


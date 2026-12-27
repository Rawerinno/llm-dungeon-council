"""One-click local launcher. Windows distribution bundles Python and web assets."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from http.server import ThreadingHTTPServer

from dungeon import __version__, ollama
from dungeon.campaigns import Manager
from dungeon.server import handler_for
from dungeon.store import Store

APP = "llm-dungeon-council"
DEFAULT_PORT = 8766
MAX_PORT = 65535
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), ollama.NoRedirect())


def default_data_dir():
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "LLMDungeonCouncil"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / APP


def acquire_lock(path: Path):
    """Hold an OS file lock until process exit, avoiding concurrent launchers."""
    f = path.open("a+b")
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0, os.SEEK_END)
            if f.tell() == 0:
                f.write(b"0")
                f.flush()
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return f
    except OSError:
        f.close()
        return None


def active_url(info_path: Path):
    try:
        info = json.loads(info_path.read_text(encoding="utf-8"))
        port, token = info["port"], info["token"]
        if type(port) is not int or not 1 <= port <= MAX_PORT:
            return None
        if not isinstance(token, str) or len(token) != 32:
            return None
        url = f"http://127.0.0.1:{port}"
        with OPENER.open(url + "/api/launcher-health", timeout=1) as response:
            result = json.loads(response.read(4096))
        if result == {"app": APP, "token": token}:
            return url
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return None


def open_browser(url, no_browser=False):
    if no_browser:
        return
    try:
        if not webbrowser.open_new_tab(url):
            print("Open this URL in your browser: " + url, flush=True)
    except Exception:
        print("Open this URL in your browser: " + url, flush=True)


def maybe_start_ollama():
    """Only start an installed local service if it isn't already reachable."""
    try:
        ollama.request("/api/version", timeout=1)
        return
    except (OSError, ValueError, TypeError):
        pass
    exe = shutil.which("ollama")
    if not exe and os.name == "nt":
        candidate = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"
        if candidate.is_file():
            exe = str(candidate)
    if not exe:
        print("Ollama not found. Install or start Ollama to run campaigns.", flush=True)
        return
    try:
        options = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if os.name == "nt" else {"start_new_session": True}
        subprocess.Popen([exe, "serve"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, **options)
        print("Attempted to start local Ollama. Refresh model status if needed.", flush=True)
    except OSError:
        print("Could not start Ollama. Install or start Ollama to run campaigns.", flush=True)


def update_intel_script(bundled, installed, marker):
    if marker.read_text(encoding="utf-8").strip()!="OpenVINO/LCM_Dreamshaper_v7-fp16-ov":
        return False
    source=bundled.read_bytes()
    if installed.read_bytes()==source:
        return False
    tmp=installed.with_suffix(".update.tmp")
    tmp.write_bytes(source)
    tmp.replace(installed)
    return True


def maybe_start_intel(directory):
    """Start an explicitly installed companion only. Never download weights here."""
    root=directory/"image-intel"
    python=root/"venv"/"Scripts"/"python.exe"
    script=root/"intel_image_server.py"
    if os.name!="nt" or not all(p.is_file() for p in (python,script,root/"model-ready.txt",root/"model"/"model_index.json")):
        return
    from dungeon.art import status
    if status("intel")["available"]:return
    try:
        # Replace just the managed companion source; reuse the downloaded model and venv.
        bundled=Path(__file__).resolve().parent/"web"/"intel_image_server.py"
        update_intel_script(bundled,script,root/"model-ready.txt")
        log=root/"service.log"
        with log.open("ab") as output:
            subprocess.Popen([str(python),str(script)],cwd=str(root),stdin=subprocess.DEVNULL,
                             stdout=output,stderr=subprocess.STDOUT,
                             creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        print("Attempted to start installed Intel image service on port 7861. Log: "+str(log),flush=True)
    except OSError:
        print("Intel image service could not start. Run the Intel setup helper.",flush=True)


def bind_server(manager, requested_port, token):
    handler = handler_for(manager, launch_token=token)
    try:
        return ThreadingHTTPServer(("127.0.0.1", requested_port), handler)
    except OSError:
        # The source-based app or another local service may already use the port.
        if requested_port == 0:
            raise
        return ThreadingHTTPServer(("127.0.0.1", 0), handler)


def launch(args):
    directory = args.data_dir
    directory.mkdir(parents=True, exist_ok=True)
    info_path = directory / "launcher.json"
    lock = acquire_lock(directory / "launcher.lock")
    if lock is None:
        for _ in range(20):
            url = active_url(info_path)
            if url:
                print(f"Dungeon Council is already running: {url}", flush=True)
                open_browser(url, args.no_browser)
                return 0
            time.sleep(.25)
        print("Another launcher is starting or busy. Wait a few seconds, then retry.", file=sys.stderr, flush=True)
        return 1
    server = None
    try:
        manager = Manager(Store(directory / "campaigns.sqlite3"))
        token = secrets.token_hex(16)
        server = bind_server(manager, args.port, token)
        port = server.server_address[1]
        url = f"http://127.0.0.1:{port}"
        tmp = directory / "launcher.tmp"
        tmp.write_text(json.dumps({"port": port, "token": token}), encoding="utf-8")
        tmp.replace(info_path)
        print(f"LLM Dungeon Council v{__version__}", flush=True)
        print(url, flush=True)
        print(f"Campaigns: {directory}", flush=True)
        print("Keep this window open while playing; press Ctrl+C or close it to stop.", flush=True)
        if not args.no_ollama:
            threading.Thread(target=maybe_start_ollama, daemon=True).start()
        if not args.no_image:
            threading.Thread(target=maybe_start_intel,args=(directory,),daemon=True).start()
        threading.Thread(target=open_browser, args=(url, args.no_browser), daemon=True).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        return 0
    finally:
        if server is not None:
            server.server_close()
        try:
            info_path.unlink(missing_ok=True)
        except OSError:
            pass
        lock.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--data-dir", type=Path, default=default_data_dir())
    parser.add_argument("--no-browser", action="store_true", help="Do not launch a browser.")
    parser.add_argument("--no-ollama", action="store_true", help="Do not attempt to start Ollama.")
    parser.add_argument("--no-image",action="store_true",help="Do not start the installed Intel image service.")
    args = parser.parse_args(argv)
    if not 0 <= args.port <= MAX_PORT:
        parser.error("Port must be from 0 to 65535; 0 chooses a free port.")
    try:
        return launch(args)
    except (OSError, ValueError) as exc:
        print(f"Startup failed: {exc}", file=sys.stderr, flush=True)
        if getattr(sys, "frozen", False) and not args.no_browser and sys.stdin and sys.stdin.isatty():
            try:
                input("Press Enter to close.")
            except (EOFError, KeyboardInterrupt):
                pass
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

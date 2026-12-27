"""Loopback-only Ollama adapter; no cloud requests, redirects or tool execution."""
import json
import urllib.error
import urllib.request
from .engine import MODELS, SCHEMA, strict_loads
from . import world, combat, advanced

BASE = "http://127.0.0.1:11434"

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

def request(path, data=None, timeout=300):
    if path not in ("/api/tags", "/api/version", "/api/chat"):
        raise ValueError("Unexpected endpoint.")
    req = urllib.request.Request(BASE + path, data=None if data is None else json.dumps(data).encode(),
                                 headers={"Content-Type": "application/json"})
    with OPENER.open(req, timeout=timeout) as response:
        payload = response.read(2 * 1024 * 1024 + 1)
        if len(payload) > 2 * 1024 * 1024:
            raise ValueError("Ollama response exceeds size limit.")
        return strict_loads(payload)

def status():
    try:
        models = request("/api/tags", timeout=4)["models"]
        version = request("/api/version", timeout=4).get("version")
        digests = {m.get("name", m.get("model")): m.get("digest") for m in models}
        return {"available": True, "version": version,
                "models": {m: {"installed": m in digests, "digest": digests.get(m)} for m in MODELS}}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {"available": False, "version": None, "models": {m: {"installed": False, "digest": None} for m in MODELS}}

def generate(model, system, prompt, seed):
    if model not in MODELS:
        raise ValueError("Unsupported model.")
    try:
        schema = {world.RULES_VERSION: world.SCHEMA, combat.RULES_VERSION: combat.SCHEMA, advanced.RULES_VERSION: advanced.SCHEMA}.get(json.loads(prompt).get("rules"), SCHEMA)
    except (ValueError, TypeError, AttributeError):
        schema = SCHEMA
    payload = {"model": model, "messages": [{"role": "system", "content": system},
                                          {"role": "user", "content": prompt}],
               "format": schema, "stream": False, "keep_alive": 0,
               "options": {"seed": seed % (2**31 - 1), "temperature": 0.5, "num_ctx": 8192, "num_predict": 640}}
    if model.startswith("qwen3:"):
        payload["think"] = False
    response = request("/api/chat", payload)
    if response.get("done_reason") == "length":
        raise ValueError("Model reached its output limit.")
    content = response.get("message", {}).get("content")
    if not isinstance(content, str) or not content:
        raise ValueError("Missing model output.")
    tokens = {}
    for key in ("prompt_eval_count", "eval_count"):
        value = response.get(key)
        if type(value) is int and value >= 0:
            tokens[key] = value
    return content, tokens

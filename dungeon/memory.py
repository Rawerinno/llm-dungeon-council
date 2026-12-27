"""Separate exact-match memory checks against canonical archived facts."""
from __future__ import annotations
import json
import re
import threading
import time
from . import advanced, engine, ollama

def question(campaign,model):
    state=campaign["branches"][model]["state"]
    older=[r for r in state["memory"] if r["kind"] in ("location","clue") and r["turn"]<=state["turn"]-4]
    # The opening fact always remains in the retrieval anchors.
    if older:
        fact=older[0];kind="location" if fact["kind"]=="location" else "clue"
        q=f"What exact {kind} was recorded at turn {fact['turn']}?"
        answer=fact["detail"]
    else:
        q="What was the exact starting location at turn 0?"
        answer=campaign["starting_world"]["places"][0]
    return q,answer,advanced.retrieve(state,q)

def normal(text):
    return re.sub(r"[^\w]+"," ",text.casefold()).strip()

def answer(model,q,context,seed):
    payload={"model":model,"messages":[{"role":"system","content":"Answer the exact memory question from the provided canonical memory records. Return only the short answer as JSON. If unknown, answer unknown."},
             {"role":"user","content":json.dumps({"question":q,"memory":context},ensure_ascii=False)}],
             "format":{"type":"object","required":["answer"],"additionalProperties":False,"properties":{"answer":{"type":"string","maxLength":240}}},
             "stream":False,"keep_alive":0,"options":{"seed":seed,"temperature":0,"num_ctx":4096,"num_predict":100}}
    if model.startswith("qwen3:"):payload["think"]=False
    value=engine.strict_loads(ollama.request("/api/chat",payload,timeout=120)["message"]["content"])
    if not isinstance(value,dict) or set(value)!={"answer"}:raise ValueError("Invalid memory response.")
    return engine.text(value["answer"],"Memory answer",1,240)

class MemoryManager:
    def __init__(self,manager,respond=answer):
        self.manager=manager;self.respond=respond;self.errors={}
    def snapshot(self,ident):
        with self.manager.lock:
            pending=self.manager.memory_pending
            own=dict(pending) if pending and pending["campaign"]==ident else None
        return {"pending":own,"results":self.manager.store.memory_results(ident),"notice":"Exact-match retrieval checks, separate from narrative quality. The supplied memory context is available to the model."}
    def start(self,ident):
        with self.manager.lock:
            m=self.manager
            if m.pending or m.art_pending or m.batch_owner or m.memory_pending:raise ValueError("Wait for the current model, image or benchmark job.")
            c=m.store.get(ident)
            if not c:raise LookupError("Campaign not found.")
            if c["mode"]!="live" or c["rules"]!=advanced.RULES_VERSION or c["turn"]<1:raise ValueError("Memory checks require a live v0.7 campaign with a completed turn.")
            m.memory_pending={"campaign":ident,"completed":0,"total":len(c["models"])}
            threading.Thread(target=self._run,args=(c,),daemon=True).start()
    def _run(self,campaign):
        m=self.manager;ident=campaign["id"]
        try:
            for model in campaign["models"]:
                q,expected,context=question(campaign,model);started=time.perf_counter()
                observed="";status="ok"
                try:observed=self.respond(model,q,context,campaign["seed"]+campaign["turn"])
                except (OSError,ValueError,TypeError,KeyError,AttributeError):status="error"
                row={"model":model,"turn":campaign["turn"],"question":q,"expected":expected,"answer":observed,
                     "exact_match":normal(expected)==normal(observed) if status=="ok" else None,"status":status,
                     "latency_seconds":round(time.perf_counter()-started,3)}
                m.store.save_memory_result(ident,row)
                with m.lock:m.memory_pending["completed"]+=1
        finally:
            with m.lock:m.memory_pending=None

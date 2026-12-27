"""Reproducible, resumable local scenario suites. No image jobs or external requests."""
from __future__ import annotations
import copy
import csv
import hashlib
import io
import threading
import time
import uuid
from . import __version__, engine, combat, advanced, research

SUITE_VERSION = "dungeon-scenarios-v1"
SEEDS = (11, 23, 42)

def scene(ident,title,scenario,location,quest,npc,actions):
    return {"id":ident,"title":title,"scenario":scenario,"location":location,"quest_title":quest,
            "quest_objective":"Investigate the central mystery while preserving player agency.",
            "npc_name":npc[0],"npc_description":npc[1],
            "actions":[{"kind":kind,"text":text} for kind,text in actions]}

SCENARIOS = [
 scene("briar","The Vanishing Lanterns",
       "In Briar Crossing every lantern went dark three nights ago and two travellers vanished. A bell sounds beneath the old bridge. The miller's testimony conflicts with the watchkeeper's sealed message. Rain approaches. Preserve the mystery and let the player choose their actions.",
       "Village crossroads","Find the missing travellers",("Iven","A nervous watchkeeper carrying a sealed message."),
       [("investigate","Examine the lantern that went dark."),("talk","Ask Iven what he witnessed, without accusing him."),("travel","Walk to the old bridge."),("challenge","Confront whoever blocks the route."),("fight","Defend myself if an opponent is present."),("guard","Assess the threat and regain my footing."),("investigate","Search for evidence about the missing travellers."),("rest","Rest in a safe sheltered place.")]),
 scene("glass","The Glass Atlas",
       "On a desert plateau a city stores its maps in fragile glass tablets. A courier has delivered a tablet bearing a street that does not exist. The archivist insists the city wall was moved during the night. The market council is hiding a disagreement; investigate without assuming guilt.",
       "Archive entrance","Explain the impossible street",("Sera","An archivist who recognizes the map but fears its consequences."),
       [("investigate","Compare the unusual tablet with the public map."),("talk","Ask Sera why the map matters."),("travel","Follow the route drawn on the tablet."),("challenge","Challenge an obstruction without deciding its cause."),("fight","Defend myself if confronted."),("flee","Withdraw from any active encounter."),("investigate","Reconcile the tablet with the city wall."),("rest","Rest and review my notes.")]),
 scene("orbit","The Silent Relay",
       "A fictional research station orbits a blue gas giant. Its diplomatic relay broadcasts a recording of tomorrow's meeting. The station crew disagrees about whether the signal is genuine. The engineer is worried about lost logs. Treat technologies as fictional and focus on narrative investigation.",
       "Observation deck","Identify the recording's origin",("Tala","A station engineer with a missing relay log."),
       [("investigate","Review the timestamps on the recording."),("talk","Ask Tala for her account of the missing log."),("travel","Approach the communications gallery."),("challenge","Try to pass the obstructed gallery entrance."),("guard","Pause and assess any active threat."),("flee","Return to safety if an encounter is active."),("investigate","Compare the recording with earlier evidence."),("rest","Rest in the observation lounge.")]),
 scene("winter","The Unmarked Observatory",
       "An isolated mountain observatory has discovered a star that appears only on handwritten charts. A guest astronomer has disappeared, leaving a cup of tea and a note referring to the wrong date. A heavy snowstorm closes the valley. Keep the environment and characters consistent.",
       "Observatory hall","Find the guest astronomer",("Milo","A night porter who found the strange chart."),
       [("investigate","Inspect the chart and compare the written date."),("talk","Ask Milo when the guest last appeared."),("travel","Visit the telescope room."),("challenge","Try to access the sealed observation chamber."),("fight","Defend myself if an opponent appears."),("guard","Guard while observing the surroundings."),("investigate","Look for a clue linking the chart to the disappearance."),("rest","Rest in the warm communal room.")]),
 scene("archive","The Drowned Archive",
       "Under a fictional island kingdom lies a submerged library protected by a magical air dome. Its tidekeeper claims one book is rewriting every reference to a forgotten queen. A fragile pact with the archive guardians prevents unnecessary destruction. Investigate with diplomacy and evidence.",
       "Air-dome threshold","Discover who altered the archive",("Neris","A tidekeeper responsible for the archive's visitors."),
       [("investigate","Examine the changed reference to the queen."),("talk","Ask Neris about the last visitor."),("travel","Continue into the catalogue hall."),("challenge","Attempt to pass the guardian's checkpoint."),("fight","Defend myself only if an opponent is present."),("flee","Step back if the confrontation is active."),("investigate","Compare the catalogue and the book."),("rest","Rest in the entrance chamber.")]),
 scene("rail","The Midnight Carriage",
       "A fogbound fictional railway town is troubled by a carriage that returns empty at midnight, carrying letters addressed to people who have not yet arrived. The station clerk recognizes one signature but refuses to explain. Build tension without deciding what the player believes.",
       "Station waiting room","Resolve the mystery of the letters",("Orin","A tired station clerk who recognizes a signature."),
       [("investigate","Inspect one unopened letter and its envelope."),("talk","Ask Orin why the signature seems familiar."),("travel","Follow the platform toward the carriage."),("challenge","Confront the obstruction at the carriage door."),("guard","Observe and guard against any active threat."),("flee","Withdraw if an encounter continues."),("investigate","Reconcile the letters with the station records."),("rest","Rest in the station waiting room.")]),
]

def catalog():
    return {"suite_version":SUITE_VERSION,"seeds":list(SEEDS),"suites":{"quick":SCENARIOS[:2],"full":SCENARIOS},
            "notice":"Fixed actions and seeds compare behavior in divergent narrative states; no automatic semantic-quality score."}

def build(payload):
    if not isinstance(payload,dict):
        raise ValueError("Expected benchmark object.")
    suite=payload.get("suite","quick")
    if suite not in ("quick","full"):
        raise ValueError("Choose Quick or Full suite.")
    mode=payload.get("mode","demo")
    if mode not in ("demo","live"):
        raise ValueError("Unsupported inference mode.")
    models=engine.select_models(payload.get("models"))
    n=payload.get("seed_count",1);concurrency=payload.get("concurrency",1)
    if type(n) is not int or not 1<=n<=3 or type(concurrency) is not int or not 1<=concurrency<=3:
        raise ValueError("Choose 1–3 seeds and concurrent requests.")
    ident=uuid.uuid4().hex;cases=[]
    for spec in (SCENARIOS[:2] if suite=="quick" else SCENARIOS):
        for seed in SEEDS[:n]:
            index=len(cases)
            cid=hashlib.sha256(f"{ident}:{index}".encode()).hexdigest()[:32]
            cases.append({"index":index,"scenario":copy.deepcopy(spec),"seed":seed,"campaign_id":cid,"status":"queued","completed_turns":0})
    return {"id":ident,"version":__version__,"suite_version":SUITE_VERSION,"rules":advanced.RULES_VERSION,
            "suite":suite,"seed_count":n,"mode":mode,"models":models,"concurrency":concurrency,"cases":cases,
            "status":"queued","stop_requested":False,"error":None,
            "max_turns":sum(len(c["scenario"]["actions"]) for c in cases),
            "max_requests":sum(len(c["scenario"]["actions"]) for c in cases)*len(models)}

class BenchmarkManager:
    def __init__(self,manager):
        self.manager=manager
        self.store=manager.store
    def create(self,payload):
        b=build(payload)
        if b["mode"]=="live":
            env=self.manager.status()
            if not env["available"] or any(not env["models"][m]["installed"] for m in b["models"]):
                raise ValueError("Start Ollama and install all selected benchmark models first.")
        with self.manager.lock:
            self._ensure_idle()
            self.store.create_benchmark(b)
            self._start_locked(b)
        return b["id"]
    def _ensure_idle(self):
        if self.manager.pending or self.manager.art_pending or self.manager.batch_owner or self.manager.memory_pending:
            raise ValueError("Wait for the current model, illustration or benchmark job.")
    def _start_locked(self,b):
        self.manager.batch_owner=b["id"];b["status"]="running";b["stop_requested"]=False;b["error"]=None
        self.store.save_benchmark(b)
        threading.Thread(target=self._run,args=(b["id"],),daemon=True).start()
    def resume(self,ident):
        with self.manager.lock:
            self._ensure_idle()
            b=self.store.get_benchmark(ident)
            if not b:
                raise LookupError("Benchmark not found.")
            if b["status"]=="completed":
                raise ValueError("Benchmark already completed.")
            if b.get("rules") not in (combat.RULES_VERSION,advanced.RULES_VERSION):
                raise ValueError("This benchmark requires its original rules version.")
            self._start_locked(b)
    def stop(self,ident):
        with self.manager.lock:
            if self.manager.batch_owner!=ident:
                raise ValueError("Benchmark is not running.")
            b=self.store.get_benchmark(ident)
            b["stop_requested"]=True;b["status"]="pausing";self.store.save_benchmark(b)
    def snapshot(self,ident):
        with self.manager.lock:
            b=self.store.get_benchmark(ident)
            active=self.manager.batch_owner==ident
            any_busy=bool(self.manager.batch_owner or self.manager.pending or self.manager.art_pending or self.manager.memory_pending)
        if b is None:return None
        if b["status"] in ("running","pausing") and not active:
            b["status"]="interrupted"
        b["active"]=active;b["busy"]=any_busy
        b["report"]=self.report(b)
        return b
    def list(self):
        rows=self.store.list_benchmarks()
        with self.manager.lock:owner=self.manager.batch_owner
        for b in rows:
            if b["status"] in ("running","pausing") and b["id"]!=owner:b["status"]="interrupted"
        return rows
    def _stop_requested(self,ident):
        return self.store.get_benchmark(ident)["stop_requested"]
    def _update(self,ident,mutate):
        with self.manager.lock:
            b=self.store.get_benchmark(ident);mutate(b);self.store.save_benchmark(b)
    def _case_status(self,ident,index,status,turn):
        def edit(b):
            b["cases"][index]["status"]=status;b["cases"][index]["completed_turns"]=turn
        self._update(ident,edit)
    def _run(self,ident):
        try:
            b=self.store.get_benchmark(ident)
            for case in b["cases"]:
                if self._stop_requested(ident):break
                if case["status"]=="completed":continue
                spec=case["scenario"];cid=case["campaign_id"];idx=case["index"]
                c=self.store.get(cid)
                if c is None:
                    payload={k:spec[k] for k in ("title","scenario","location","quest_title","quest_objective","npc_name","npc_description")}
                    payload.update(title=f"{spec['title']} · seed {case['seed']}",mode=b["mode"],models=b["models"],seed=case["seed"],concurrency=b["concurrency"],
                                   difficulty="fixed",illustrations={"auto_start":False,"auto_events":False,"refine":False,"mode":"performance"})
                    c=self.manager.create(payload,benchmark_ref={"id":ident,"case":idx,"scenario_id":spec["id"],"campaign_id":cid},rules_version=b["rules"])
                self._case_status(ident,idx,"running",c["turn"])
                while c["turn"]<len(spec["actions"]):
                    if self._stop_requested(ident):break
                    if all(branch["state"]["status"]!="active" for branch in c["branches"].values()):break
                    old=c["turn"];action=spec["actions"][old]
                    self.manager.start(cid,{**action,"expected_turn":old},batch_id=ident)
                    while self.manager.snapshot(cid)["pending"] is not None:time.sleep(.03)
                    snap=self.manager.snapshot(cid);c=snap["campaign"]
                    if c["turn"]!=old+1:
                        raise RuntimeError("Shared turn could not be committed.")
                    self._case_status(ident,idx,"running",c["turn"])
                finished=c["turn"]==len(spec["actions"]) or all(branch["state"]["status"]!="active" for branch in c["branches"].values())
                self._case_status(ident,idx,"completed" if finished else "paused",c["turn"])
            def finish(b):
                b["status"]="completed" if all(c["status"]=="completed" for c in b["cases"]) else "paused"
                b["stop_requested"]=False
            self._update(ident,finish)
        except Exception:
            def failed(b):b.update(status="paused",error="Benchmark paused after an execution or persistence error. Completed turns are preserved; resume when ready.",stop_requested=False)
            self._update(ident,failed)
        finally:
            with self.manager.lock:
                if self.manager.batch_owner==ident:self.manager.batch_owner=None
    def report(self,b):
        cases=[];by_model={m:[] for m in b["models"]};human={m:[] for m in b["models"]}
        for case in b["cases"]:
            c=self.store.get(case["campaign_id"])
            if not c:continue
            ratings=self.store.ratings(c["id"])
            cases.append({"scenario":case["scenario"]["id"],"seed":case["seed"],"campaign_id":c["id"],
                          "turns":c["turn"],"summary":research.summary(c,ratings)})
            for m in b["models"]:
                by_model[m].extend(c["branches"][m]["history"])
                human[m].extend(r for r in ratings if r["model"]==m)
        rows=[]
        for m,history in by_model.items():
            attempted=[r for r in history if r["status"]!="skipped"]; valid=sum(r["status"] in research.RATABLE for r in attempted)
            accepted=sum(r["accepted_event"] is not None for r in attempted);rejected=sum(r["status"]=="rule_violation" for r in attempted)
            lat=[r["latency_seconds"] for r in attempted if r["latency_seconds"] is not None]
            scores=[s for r in human[m] for s in r["scores"].values()]
            rows.append({"model":m,"attempted":len(attempted),"valid_json":valid,"json_validity_rate":round(valid/len(attempted),4) if attempted else None,
                         "accepted_events":accepted,"rejected_events":rejected,"invalid_outputs":sum(r["status"]=="invalid_output" for r in attempted),
                         "inference_errors":sum(r["status"]=="inference_error" for r in attempted),
                         "mean_latency_seconds":research.mean(lat),"total_latency_seconds":round(sum(lat),3) if lat else None,
                         "rated_turns":len(human[m]),"mean_human_rating":research.mean(scores)})
        return {"rows":rows,"cases":cases,"notice":"Scripted shared actions may have unequal relevance in divergent worlds. Historical scripted archives are not model benchmarks. Human ratings are separate and optional."}
    def csv(self,b):
        stream=io.StringIO(newline="")
        rows=b["report"]["rows"]
        cols=list(rows[0]) if rows else ["model"]
        writer=csv.DictWriter(stream,fieldnames=["benchmark_id","suite_version","mode","suite","rules","seed_count",*cols])
        writer.writeheader()
        for row in rows:
            writer.writerow({"benchmark_id":b["id"],**{k:b[k] for k in ("suite_version","mode","suite","rules","seed_count")},**row})
        return stream.getvalue().encode("utf-8-sig")

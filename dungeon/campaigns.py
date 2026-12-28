"""Campaign lifecycle, bounded per-turn concurrency and archive metrics."""
from __future__ import annotations
import copy
import concurrent.futures
import threading
import time
import uuid
import re
import json
import textwrap
from datetime import datetime, timezone
from . import __version__, engine, ollama, world, combat, advanced, cinematic, fighter, expedition
from .art import settings as illustration_settings

def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def create(payload, environment=None, rules_version=None):
    if not isinstance(payload, dict):
        raise ValueError("Expected campaign object.")
    models = engine.select_models(payload.get("models"))
    mode = payload.get("mode", "demo")
    if mode not in ("demo", "live"):
        raise ValueError("Unknown mode.")
    seed = payload.get("seed", 42)
    if type(seed) is not int or not 0 <= seed <= 2**31 - 1:
        raise ValueError("Seed must be an integer from 0 to 2147483647.")
    concurrency = payload.get("concurrency", 1)
    if type(concurrency) is not int or not 1 <= concurrency <= 3:
        raise ValueError("Concurrency must be 1–3.")
    title = engine.text(payload.get("title"), "Title", 1, 100)
    scenario = engine.text(payload.get("scenario"), "Scenario", 1, 3000)
    location = engine.text(payload.get("location"), "Location", 1, 120)
    env = environment if mode == "live" else None
    if mode == "live":
        if not env or not env["available"]:
            raise ValueError("Ollama is unavailable. Start Ollama and refresh the installed models.")
        missing = [m for m in models if not env["models"][m]["installed"]]
        if missing:
            raise ValueError("Install selected models first: " + ", ".join(missing))
    narration=payload.get("narration","detailed")
    if narration not in ("concise","detailed"):
        raise ValueError("Choose concise or detailed narration.")
    requested=payload.get("ruleset", advanced.RULES_VERSION)
    if requested not in (advanced.RULES_VERSION,fighter.RULES_VERSION,expedition.RULES_VERSION):
        raise ValueError("Choose a supported ruleset.")
    if rules_version is None and requested in (fighter.RULES_VERSION,expedition.RULES_VERSION):
        rules_version=requested
    if rules_version==fighter.RULES_VERSION and len(models)!=1:
        raise ValueError("Fighter adventures use one Game Master.")
    council = None
    if rules_version==expedition.RULES_VERSION:
        if set(models)!=set(engine.MODELS):raise ValueError("Duskbound Expedition requires all six council models.")
        council=expedition.council(models);models=models[:1]
    hero = fighter.character(payload) if rules_version in (fighter.RULES_VERSION,expedition.RULES_VERSION) else world.character(payload)
    if rules_version==expedition.RULES_VERSION:
        payload={**payload,"quest_title":payload.get("quest_title") or title[:80],"quest_objective":payload.get("quest_objective") or "Discover the source of the mystery and protect your companions."}
    blueprint = world.blueprint(payload, scenario, location)
    rules = expedition if rules_version==expedition.RULES_VERSION else fighter if rules_version==fighter.RULES_VERSION else combat if rules_version == combat.RULES_VERSION else advanced
    level = advanced.difficulty(payload.get("difficulty","adaptive"))
    illustrations = illustration_settings(payload)
    return {"schema": "dungeon-campaign-v1", "version": __version__, "rules": rules.RULES_VERSION, "difficulty":level, "narration":narration, "character": hero, "starting_world": blueprint, "illustrations": illustrations,
            "id": uuid.uuid4().hex, "title": title, "scenario": scenario, "mode": mode,
            "seed": seed, "concurrency": concurrency, "models": models, "environment": env, **({"council":council} if council else {}),
            "inference_settings": {"temperature": 0.5, "context_tokens": 8192, "output_tokens": cinematic.output_limit(narration=="concise", cinematic.enabled({"illustrations": illustrations})), "narration":narration,
                                   "keep_alive_seconds": 0, "recent_history_turns": 4 if rules is advanced else 6, "retrieved_memory_records": 12 if rules is advanced else 0, "seed_policy": "campaign seed + turn"},
            "created": now(), "updated": now(), "turn": 0, "actions": [], "branches": {
                m: {"state": rules.initial_state(location, hero, blueprint, level) if rules is advanced else rules.initial_state(location,hero,blueprint), "history": []} for m in models}}

def concise_text(text, sentences=3, words=38, chars=300):
    """Display-only safety net: preserve original response in archive and research."""
    normalized=" ".join(text.split())
    parts=re.split(r"(?<=[.!?])\s+",normalized)
    visible=" ".join(parts[:sentences])
    truncated=len(parts)>sentences
    if len(visible.split())>words:
        visible=" ".join(visible.split()[:words]);truncated=True
    if len(visible)>chars:
        return textwrap.shorten(visible,width=chars,placeholder="…")
    return visible+("…" if truncated and not visible.endswith(("!","?",".")) else "")

def narration_prompt(system, prompt, style):
    if style!="concise":return system,prompt
    value=json.loads(prompt);value["narration_style"]="concise"
    system+=(" BREVITY IS ESSENTIAL: narrate in 2–3 short, easy English sentences, at most 38 words and 300 characters. Keep each sentence around 8–12 words. Use simple, direct language. "
             "Focus on one clear result and one vivid detail. Avoid explaining dice or repeating engine numbers; the UI shows them. "
             "Give 2 or 3 optional action suggestions, each 2–5 words (at most 48 characters), using plain English. "
             "No headings, flowery exposition or long dialogue. The player can freely type any other action.")
    return system,json.dumps(value,ensure_ascii=False)


def requires_roll(campaign, action):
    """Decide whether a check is required without invoking the seeded die."""
    kind=action["kind"]
    rules=campaign.get("rules")
    if rules in (fighter.RULES_VERSION,expedition.RULES_VERSION):
        module=expedition if rules==expedition.RULES_VERSION else fighter
        return any(module.requires_roll(b["state"],action) for b in campaign["branches"].values())
    if kind in ("rest","heal","routine",*advanced.TRADE):
        return False
    for branch in campaign["branches"].values():
        state=branch["state"]
        if state["status"]!="active":
            continue
        if rules in (combat.RULES_VERSION,advanced.RULES_VERSION):
            foe=state.get("encounter")
            if foe:
                if kind not in ("fight","guard","flee") or (kind=="fight" and state["stamina"]==0):
                    continue
            elif kind in ("fight","guard","flee"):
                continue
        return True
    return False


def run_branch(campaign, model, action, generate=ollama.generate):
    branch = campaign["branches"][model]
    turn = campaign["turn"] + 1
    rules = {expedition.RULES_VERSION:expedition, fighter.RULES_VERSION:fighter, advanced.RULES_VERSION:advanced, combat.RULES_VERSION: combat, world.RULES_VERSION: world}.get(campaign.get("rules"), engine)
    state, mechanics = rules.resolve(branch["state"], campaign["seed"], turn, action["kind"], **({"item_id":action.get("item_id")} if rules is advanced else {"action":action} if rules in (fighter,expedition) else {}))
    started = time.perf_counter()
    status, error, tokens = "ok", None, {}
    narrative, choices, proposal, accepted = "", [], None, None
    planned = campaign["mode"] == "live" and cinematic.enabled(campaign)
    image_plan = None
    advice=[]
    engine_only=False
    if branch["state"]["status"] != "active":
        status = "skipped"
        narrative = "This branch has already ended."
    else:
        try:
            if rules is expedition and (action["kind"] in ("step","dodge","second_wind") and state["expedition"]["battle"] or not mechanics["success"] and mechanics["roll"] is None):
                raw = rules.demo_response(campaign,branch,action,mechanics,state)
                engine_only=True;planned=False
            elif campaign["mode"] == "demo":
                raw = rules.demo_response(campaign, branch, action, mechanics, state)
            else:
                system, prompt = rules.prompt_payload(campaign, branch, action, mechanics, state)
                if rules is expedition:
                    advice=expedition.advisors(campaign,action,mechanics,state,generate)
                    context=json.loads(prompt);context["council_advice"]=[{"role":a["role"],"advice":a["advice"]} for a in advice if a["status"]=="ok"];prompt=json.dumps(context,ensure_ascii=False)
                system,prompt=narration_prompt(system,prompt,campaign.get("narration","detailed"))
                if planned:
                    payload = json.loads(prompt)
                    payload["image_plan"] = True
                    prompt = json.dumps(payload, ensure_ascii=False)
                    system += cinematic.PLAN_INSTRUCTION
                raw, tokens = generate(model, system, prompt, campaign["seed"] + turn)
            raw, image_plan = cinematic.unpack(raw, planned)
            output = rules.parse_output(raw)
            narrative, choices, proposal = output["narrative"], output["choices"], output["event"]
            state, rejection = rules.apply_event(state, mechanics, proposal)
            if rejection:
                status, error = "rule_violation", rejection
            elif proposal["kind"] != "none":
                accepted = proposal
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            status, error = "invalid_output", "Model response was missing, malformed or exceeded limits."
        except OSError:
            status, error = "inference_error", "Local model request failed or timed out."
        if not narrative:
            narrative = "No valid narration was received. The engine outcome is still recorded."
    storyboard = {"image_plan":[],"image_plan_source":"engine"} if engine_only else {}
    if planned and status in ("ok", "rule_violation"):
        if status == "rule_violation":
            # Never commission illustrations of a rejected model-proposed event.
            image_plan, source = [], "rejected_event"
        elif image_plan is None:
            image_plan = [{"caption": "Current scene", "description": concise_text(narrative, 3, 35, cinematic.MAX_DESCRIPTION)[:cinematic.MAX_DESCRIPTION]}]
            source = "fallback"
        else:
            source = "model"
        storyboard = {"image_plan": image_plan, "image_plan_source": source}
    latency = round(time.perf_counter() - started, 3) if status != "skipped" else None
    return {"turn": turn, "action": copy.deepcopy(action), "state": state, "mechanics": mechanics,
            "narrative": narrative, "choices": choices, **storyboard, **({"council_advice":advice,"director":model if advice else None,"engine_only":engine_only} if rules is expedition else {}),
            **({"display_narrative":concise_text(narrative),"choice_labels":[concise_text(c,1,5,48) for c in choices]} if campaign.get("narration")=="concise" else {}),
            "proposed_event": proposal,
            "accepted_event": accepted, "status": status, "error": error, "latency_seconds": latency,
            "tokens": tokens, "output_token_limit": cinematic.output_limit(campaign.get("narration")=="concise", planned), "simulated": campaign["mode"] == "demo"}

def validate_action(payload, rules=None):
    if rules in (fighter.RULES_VERSION,expedition.RULES_VERSION) and isinstance(payload,dict) and payload.get("kind")!="auto":
        return (expedition if rules==expedition.RULES_VERSION else fighter).validate_action(payload)
    if not isinstance(payload, dict) or payload.get("kind") not in (*advanced.ACTIONS,"auto"):
        raise ValueError("Choose a supported action type.")
    a={"kind": payload["kind"], "text": engine.text(payload.get("text"), "Player action", 1, 600)}
    if a["kind"] in advanced.TRADE:
        item=payload.get("item_id")
        if not isinstance(item,str) or item not in advanced.EQUIPMENT:raise ValueError("Choose an item.")
        a["item_id"]=item
    return a

def metrics(campaign):
    rows = []
    for model, branch in campaign["branches"].items():
        history = branch["history"]
        attempted = [r for r in history if r["status"] != "skipped"]
        times = [r["latency_seconds"] for r in attempted if r["latency_seconds"] is not None]
        valid = sum(r["status"] in ("ok", "rule_violation") for r in attempted)
        rows.append({"model": model, "turns": len(history), "attempted": len(attempted),
                     "valid_json": valid, "rule_violations": sum(r["status"] == "rule_violation" for r in attempted),
                     "invalid_outputs": sum(r["status"] == "invalid_output" for r in attempted),
                     "inference_errors": sum(r["status"] == "inference_error" for r in attempted),
                     "accepted_events": sum(r["accepted_event"] is not None for r in attempted),
                     "mean_latency_seconds": round(sum(times)/len(times), 3) if times else None})
    return rows

class Manager:
    """One shared turn at a time across the local app; SQLite stores completed turns."""
    def __init__(self, store, generate=ollama.generate, status=ollama.status, classify=ollama.classify_action):
        self.store, self.generate, self.status, self.classify = store, generate, status, classify
        self.lock = threading.Lock()
        self.pending = None
        self.roll_signal = None
        self.roll_clicked_at = None
        self.art_pending = None
        self.batch_owner = None
        self.memory_pending = None
        self.last_errors = {}
        self.on_turn_saved = None
    def create(self, payload, benchmark_ref=None, rules_version=None):
        env = self.status() if isinstance(payload, dict) and payload.get("mode") == "live" else None
        c = create(payload, env, rules_version=rules_version)
        if benchmark_ref is not None:
            c["id"] = benchmark_ref["campaign_id"]
            c["benchmark"] = {k:v for k,v in benchmark_ref.items() if k != "campaign_id"}
        self.store.create(c)
        return c
    def snapshot(self, ident):
        with self.lock:
            c = self.store.get(ident)
            if c is None:
                return None
            pending = copy.deepcopy(self.pending) if self.pending and self.pending["campaign"] == ident else None
            error = self.last_errors.get(ident)
        return {"campaign": c, "pending": pending, "last_error": error, "metrics": metrics(c)}
    def start(self, ident, payload, batch_id=None):
        if not isinstance(payload,dict):raise ValueError("Expected action object.")
        manual_roll=payload.get("manual_roll",False)
        if type(manual_roll) is not bool:
            raise ValueError("Invalid manual-roll preference.")
        if batch_id:manual_roll=False
        with self.lock:
            if self.batch_owner and self.batch_owner != batch_id:
                raise ValueError("A benchmark is running. Pause it before taking a manual turn.")
            art=self.art_pending
            overlap=art and art.get("background") and art["campaign"]==ident and art["phase"]!="refining" and batch_id is None
            if self.pending or (art and not overlap) or self.memory_pending:
                raise ValueError("A shared turn or blocking image job is already running. Wait for it to finish.")
            campaign = self.store.get(ident)
            if campaign is None:
                raise LookupError("Campaign not found.")
            action = validate_action(payload,campaign.get("rules"))
            allowed={expedition.RULES_VERSION:expedition.ACTIONS,fighter.RULES_VERSION:fighter.ACTIONS,advanced.RULES_VERSION:advanced.ACTIONS,combat.RULES_VERSION:combat.ACTIONS}.get(campaign.get("rules"),engine.ACTIONS)
            if action["kind"]=="auto":
                if batch_id or campaign["mode"]!="live" or campaign["rules"] not in (advanced.RULES_VERSION,fighter.RULES_VERSION,expedition.RULES_VERSION) or len(campaign["models"])!=1:
                    raise ValueError("Automatic intent is available for single-model live adventures.")
            elif action["kind"] not in allowed:
                raise ValueError("This archived campaign uses an older ruleset.")
            if payload.get("expected_turn") != campaign["turn"] or type(payload.get("expected_turn")) is not int:
                raise ValueError("Campaign changed. Refresh before sending another action.")
            if campaign["turn"] >= engine.MAX_TURNS:
                raise ValueError("Campaign has reached the 100-turn limit.")
            if all(b["state"]["status"] != "active" for b in campaign["branches"].values()):
                raise ValueError("All branches have ended. Create a new campaign.")
            if campaign["rules"]==expedition.RULES_VERSION and action["kind"]!="auto":
                reason=expedition.blocked(campaign["branches"][campaign["models"][0]]["state"],action)
                if reason:raise ValueError(reason)
            self.last_errors.pop(ident, None)
            focus=payload.get("art_model")
            if focus not in campaign["models"]:focus=None
            self.pending = {"campaign": ident, "art_model":focus, "turn": campaign["turn"] + 1, "total": len(campaign["models"]), "completed": [], "phase":"interpreting" if action["kind"]=="auto" else "preparing","action_text":action["text"]}
            pending = copy.deepcopy(self.pending)
            threading.Thread(target=self._run, args=(campaign, action, manual_roll), daemon=True).start()
        return pending
    def roll(self, ident, payload, cancel=False):
        """One authenticated-by-local-context click for the pending turn; no rerolls."""
        if not isinstance(payload,dict) or type(payload.get("turn")) is not int or not isinstance(payload.get("roll_id"),str):
            raise ValueError("Invalid dice request.")
        with self.lock:
            p=self.pending
            if (not p or p["campaign"]!=ident or p["phase"]!="awaiting_roll"
                    or p["turn"]!=payload["turn"] or p.get("roll_id")!=payload["roll_id"]
                    or self.roll_signal is None):
                raise ValueError("This roll is no longer waiting. Refresh the adventure.")
            if cancel:
                p["phase"]="cancelled"
                self.roll_signal.set()
                return {"cancelled":True}
            # Reveal the seeded value only on the authenticated click.
            # A private prediction may already have evaluated this same value.
            campaign=self.store.get(ident)
            if campaign is None:raise LookupError("Campaign not found.")
            value=engine.die(campaign["seed"],p["turn"])
            self.roll_clicked_at=time.perf_counter()
            p.update(phase="narrating",roll=value)
            self.roll_signal.set()
            return {"roll":value,"turn":p["turn"]}

    def _run(self, campaign, action, manual_roll=False):
        ident, expected = campaign["id"], campaign["turn"]
        started = time.perf_counter()
        try:
            if action["kind"]=="auto":
                try:
                    classified=self.classify(campaign["models"][0],campaign,action["text"],campaign["seed"]+expected+1)
                    # Validate again even when a test adapter or custom classifier is used.
                    resolved=validate_action({"text":action["text"],**classified},campaign.get("rules"))
                    if resolved["kind"]=="auto":raise ValueError("Recursive auto intent.")
                    action={**resolved,"input_kind":"auto","classification_seconds":round(time.perf_counter()-started,3)}
                    if campaign["rules"]==expedition.RULES_VERSION:
                        reason=expedition.blocked(campaign["branches"][campaign["models"][0]]["state"],action)
                        if reason:
                            with self.lock:self.last_errors[ident]=reason
                            return
                except (OSError,ValueError,TypeError,KeyError,AttributeError,RecursionError):
                    with self.lock:
                        self.last_errors[ident]="Could not interpret that action. Try clearer wording or choose an action type in Advanced controls."
                    return
            clicked_roll=None
            predictive=manual_roll and campaign["mode"]=="live" and requires_roll(campaign,action)
            waiting_started=None
            ready_at=None
            if manual_roll and (predictive or requires_roll(campaign,action)):
                signal=threading.Event()
                waiting_started=time.perf_counter()
                with self.lock:
                    self.roll_signal=signal
                    self.pending.update(phase="awaiting_roll",roll_id=uuid.uuid4().hex)
                    if predictive:
                        self.pending["prediction"]="preparing"
                    if campaign.get("rules") in (fighter.RULES_VERSION,expedition.RULES_VERSION):
                        module=expedition if campaign["rules"]==expedition.RULES_VERSION else fighter
                        self.pending["roll_label"]=module.roll_label(campaign["branches"][campaign["models"][0]]["state"],action)
                action={**action,"roll_trigger":"player"}
                if not predictive:
                    signal.wait()
                    with self.lock:
                        if self.pending["phase"]=="cancelled":
                            return
                        clicked_roll=self.pending["roll"]
                        clicked_at=self.roll_clicked_at
                    wait_seconds=clicked_at-waiting_started
                    started+=wait_seconds
                    action["roll_wait_seconds"]=round(wait_seconds,3)
            else:
                with self.lock:self.pending["phase"]="narrating"

            # The die is a pure function of the seed and turn. Prepare the exact
            # result once, on a detached snapshot, instead of guessing two
            # narratives that could misstate critical hits or secondary dice.
            # No world state, story, image plan or event is exposed or saved here.
            draft_campaign=copy.deepcopy(campaign) if predictive else campaign
            def prepare(model):
                with self.lock:
                    if self.pending["phase"]=="cancelled":
                        return None
                return run_branch(draft_campaign,model,action,self.generate)
            rows = {}
            with concurrent.futures.ThreadPoolExecutor(max_workers=campaign["concurrency"]) as pool:
                tasks = {pool.submit(prepare,model):model for model in campaign["models"]}
                for future in concurrent.futures.as_completed(tasks):
                    model=tasks[future]
                    result=future.result()
                    if result is not None:
                        rows[model]=result
                    with self.lock:
                        if self.pending["phase"]=="narrating":
                            self.pending["completed"].append(model)
            if predictive:
                ready_at=time.perf_counter()
                with self.lock:
                    if self.pending["phase"]=="cancelled":
                        return
                    self.pending["prediction"]="ready"
                signal.wait()
                with self.lock:
                    if self.pending["phase"]=="cancelled":
                        return
                    clicked_roll=self.pending["roll"]
                    clicked_at=self.roll_clicked_at
                    self.pending["completed"]=list(rows)
                # Only idle time AFTER the draft was ready is excluded from
                # processing wall time; overlapped inference still counts.
                started+=max(0,clicked_at-ready_at)
                action.update(roll_wait_seconds=round(clicked_at-waiting_started,3),
                              prediction_seconds=round(ready_at-waiting_started,3),
                              post_roll_seconds=round(max(0,time.perf_counter()-clicked_at),3),
                              prediction_ready_before_click=ready_at<=clicked_at)
            for result in rows.values():
                actual=result["mechanics"].get("roll")
                if clicked_roll is not None and actual is not None and actual!=clicked_roll:
                    raise ValueError("Dice result changed during resolution.")
                # Attach click telemetry only after the click, not to the prompt.
                result["action"]=copy.deepcopy(action)
            for model, result in rows.items():
                campaign["branches"][model]["state"] = result["state"]
                campaign["branches"][model]["history"].append(result)
            campaign["turn"] += 1
            campaign["actions"].append({"turn": campaign["turn"], **action,
                                        "wall_seconds": round(time.perf_counter()-started, 3)})
            campaign["updated"] = now()
            self.store.save(campaign, expected)
            with self.lock:
                if self.on_turn_saved:
                    try:
                        self.on_turn_saved(campaign,self.pending.get("art_model"))
                    except Exception:
                        pass  # Art is optional; the committed turn remains authoritative.
        except Exception:
            # Do not expose private prompt text, local paths or tracebacks to the browser.
            with self.lock:
                self.last_errors[ident] = "Turn could not be saved. No partial turn was committed; retry."
        finally:
            with self.lock:
                self.pending = None
                self.roll_signal = None
                self.roll_clicked_at = None


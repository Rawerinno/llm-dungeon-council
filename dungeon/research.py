"""Descriptive model comparisons and identity-hidden human assessments."""
from __future__ import annotations
import csv
import hashlib
import io
from . import engine

RUBRIC = {
    "coherence": {"label":"Narrative coherence","description":"Respects established facts and connects events logically."},
    "agency": {"label":"Player agency","description":"Responds to the chosen action without deciding for the player."},
    "creativity": {"label":"Creativity","description":"Specific, engaging and varied narrative rather than generic filler."},
    "rules": {"label":"Rule fidelity","description":"Narration respects the resolved dice outcome and engine state."},
    "memory": {"label":"World continuity","description":"Maintains established characters, locations and quest history."},
}
RATABLE = ("ok","rule_violation")

def codes(campaign, turn):
    # Deterministic pseudorandom order; not the order of the selected models.
    return dict(zip("ABCDEF", sorted(campaign["models"],key=lambda m:hashlib.sha256(f"{campaign['id']}:{turn}:{m}".encode()).digest())))

def turn_number(campaign, value):
    if type(value) is not int or not 1 <= value <= campaign["turn"]:
        raise ValueError("Choose a completed turn.")
    return value

def review(campaign, turn, ratings):
    turn_number(campaign,turn)
    previous = {(r["model"],r["turn"]):r for r in ratings}
    rows=[]
    for code,model in codes(campaign,turn).items():
        branch=campaign["branches"][model]; row=branch["history"][turn-1]
        earlier=branch["history"][max(0,turn-4):turn-1]
        prior_state=earlier[-1]["state"] if earlier else None
        rows.append({"code":code,"narrative":row["narrative"],"choices":row["choices"],
                     "outcome":row["mechanics"]["summary"],"accepted_event":row["accepted_event"],
                     "status":row["status"],"rateable":row["status"] in RATABLE,
                     "recent_context":[{"turn":r["turn"],"narrative":r["narrative"],"accepted_event":r["accepted_event"]} for r in earlier],
                     "prior_state":prior_state,"after_state":row["state"],
                     "rating":({k:previous[(model,turn)][k] for k in ("scores","notes")} if (model,turn) in previous else None)})
    return {"turn":turn,"scenario":campaign["scenario"],"action":campaign["actions"][turn-1],"rubric":RUBRIC,"rows":rows,
            "mode":campaign["mode"],"notice":"Model labels are hidden in this view. Prior exposure, model writing style and other screens can reveal identity."}

def validate_rating(campaign,payload):
    if not isinstance(payload,dict):
        raise ValueError("Expected rating object.")
    turn=turn_number(campaign,payload.get("turn")); model=codes(campaign,turn).get(payload.get("code")) if isinstance(payload.get("code"),str) else None
    if not model or campaign["branches"][model]["history"][turn-1]["status"] not in RATABLE:
        raise ValueError("This response is not available for human rating.")
    scores=payload.get("scores")
    if not isinstance(scores,dict) or set(scores)!=set(RUBRIC) or any(type(v) is not int or not 1<=v<=5 for v in scores.values()):
        raise ValueError("Rate every dimension from 1 to 5.")
    notes=engine.text(payload.get("notes",""),"Notes",0,500)
    return {"model":model,"turn":turn,"scores":scores,"notes":notes}

def mean(xs):
    return round(sum(xs)/len(xs),3) if xs else None

def summary(campaign,ratings):
    out=[]
    for model in campaign["models"]:
        branch=campaign["branches"][model];history=branch["history"]
        attempted=[r for r in history if r["status"]!="skipped"]; valid=[r for r in attempted if r["status"] in RATABLE]
        rateable=len(valid); rated=[r for r in ratings if r["model"]==model]
        accepted=sum(r["accepted_event"] is not None for r in attempted); rejected=sum(r["status"]=="rule_violation" for r in attempted)
        dims={k:mean([r["scores"][k] for r in rated]) for k in RUBRIC}
        latencies=[r["latency_seconds"] for r in attempted if r.get("latency_seconds") is not None]
        def token_sum(key):
            vals=[r.get("tokens",{}).get(key) for r in attempted]
            known=[v for v in vals if type(v) is int and v>=0]
            return sum(known) if known else None
        out.append({"model":model,"attempted":len(attempted),"valid_json":len(valid),
                    "json_validity_rate":round(len(valid)/len(attempted),4) if attempted else None,
                    "accepted_events":accepted,"rejected_events":rejected,
                    "event_acceptance_rate":round(accepted/(accepted+rejected),4) if accepted+rejected else None,
                    "mean_latency_seconds":mean(latencies),"prompt_tokens":token_sum("prompt_eval_count"),"output_tokens":token_sum("eval_count"),
                    "rated_turns":len(rated),"rateable_turns":rateable,
                    "rating_coverage":round(len(rated)/rateable,4) if rateable else None,"dimension_means":dims,
                    "mean_human_rating":mean([v for r in rated for v in r["scores"].values()]),
                    "quests_completed":sum(q["status"]=="completed" for q in branch["state"].get("quests",[])),
                    "encounters_won":len(branch["state"].get("defeated",[]))})
    return {"rubric":RUBRIC,"rows":out,"mode":campaign["mode"],"notice":"Human ratings are subjective and descriptive. Different branch states can create different difficulty. Demo ratings and latency are not model performance."}

def to_csv(campaign,ratings):
    result=summary(campaign,ratings)
    stream=io.StringIO(newline="")
    cols=["model","attempted","valid_json","json_validity_rate","accepted_events","rejected_events","event_acceptance_rate","mean_latency_seconds","prompt_tokens","output_tokens","rated_turns","rateable_turns","rating_coverage","mean_human_rating","quests_completed","encounters_won"]
    writer=csv.DictWriter(stream,fieldnames=["campaign_id","mode","rules","seed",*cols,*RUBRIC])
    writer.writeheader()
    for r in result["rows"]:
        writer.writerow({"campaign_id":campaign["id"],"mode":campaign["mode"],"rules":campaign["rules"],"seed":campaign["seed"],**{k:r[k] for k in cols},**r["dimension_means"]})
    return stream.getvalue().encode("utf-8-sig")

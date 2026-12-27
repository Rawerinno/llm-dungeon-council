"""Lantern Rules v3: bounded encounters, stamina, consumables, advancement."""
from __future__ import annotations
import copy
import json
from . import engine, world

RULES_VERSION = "lantern-rules-v3"
ACTIONS = (*engine.ACTIONS, "fight", "guard", "flee", "heal")
COMBAT_ACTIONS = ("fight", "guard", "flee", "heal")
MAX_LEVEL = 5
XP_PER_LEVEL = 4
EVENTS = (*world.EVENTS, "encounter")
SCHEMA = copy.deepcopy(world.SCHEMA)
SCHEMA["properties"]["event"]["properties"]["kind"]["enum"] = list(EVENTS)

def initial_state(location, hero, starting_world):
    return {**world.initial_state(location, hero, starting_world), "level": 1, "xp": 0,
            "stamina": 3, "max_stamina": 3, "healing_draughts": 1,
            "encounter": None, "defeated": []}

def advance(s, points):
    s["xp"] += points
    next_level = min(MAX_LEVEL, 1 + s["xp"] // XP_PER_LEVEL)
    if next_level > s["level"]:
        gain = 2 * (next_level - s["level"])
        s["max_hp"] += gain
        s["hp"] = min(s["max_hp"], s["hp"] + gain)
        s["level"] = next_level
        return f" Level {next_level} reached; +{gain} max HP."
    return ""

def outcome(kind, roll=None, modifier=None, success=False, summary="", allowed=None):
    return {"kind": kind, "roll": roll, "modifier": modifier, "target": 11 if roll is not None else None,
            "success": success, "summary": summary, "allowed_events": allowed or []}

def damage(s, amount):
    s["hp"] = max(0, s["hp"] - amount)
    if s["hp"] == 0:
        s["status"] = "ended"

def resolve(state, seed, turn, kind, difficulty=11, attack_bonus=0, armor=0):
    if kind not in ACTIONS or type(seed) is not int or type(turn) is not int or turn != state["turn"] + 1:
        raise ValueError("Invalid action or turn.")
    s = copy.deepcopy(state); s["turn"] = turn
    if state["status"] != "active":
        return s, outcome(kind, summary="Adventure already ended.")
    foe = s["encounter"]
    if kind == "heal":
        if not s["healing_draughts"]:
            return s, outcome(kind, summary="No healing draught remains.")
        if s["hp"] == s["max_hp"]:
            return s, outcome(kind, summary="Already at full HP; draught retained.")
        s["healing_draughts"] -= 1
        healed = min(4, s["max_hp"] - s["hp"]);s["hp"] += healed
        if foe:
            damage(s, 1)
        return s, outcome(kind, success=True, summary=f"Healing draught restored {healed} HP." + (" The foe retaliates for 1 HP." if foe else ""))
    if foe and kind not in COMBAT_ACTIONS:
        return s, outcome(kind, summary="Encounter active: choose Fight, Guard, Flee or Heal. No state change.")
    if not foe and kind in ("fight", "guard", "flee"):
        return s, outcome(kind, summary="No active encounter in this branch. No state change.")
    if foe:
        attr = s["character"]["attributes"]
        if kind == "fight" and s["stamina"] == 0:
            return s, outcome(kind, summary="No stamina. Guard or flee; no state change.")
        key = {"fight":"might","guard":"wits","flee":"agility"}[kind]
        roll = engine.die(seed, turn);modifier = attr[key];success = roll + modifier >= difficulty
        desc = f"d20 {roll} + {modifier} vs {difficulty}: {'success' if success else 'failure'}."
        if kind == "fight":
            s["stamina"] -= 1
            if success:
                hit = 2 + modifier + attack_bonus
                foe["hp"] = max(0, foe["hp"] - hit)
                desc += f" Dealt {hit} damage."
                if not foe["hp"]:
                    s["defeated"].append({"name":foe["name"],"turn":turn,"location":s["location"]})
                    s["encounter"] = None
                    desc += " Encounter won. +2 XP." + advance(s, 2)
            else:
                loss=max(1,2-armor);damage(s,loss);desc += f" Lost {loss} HP."
        elif kind == "guard":
            old = s["stamina"];s["stamina"] = min(s["max_stamina"],old+1)
            desc += f" Restored {s['stamina']-old} stamina."
            if not success:
                damage(s,1);desc += " Lost 1 HP."
        else:
            if success:
                s["encounter"] = None;desc += " Escaped the encounter."
            else:
                damage(s,2);desc += " Lost 2 HP."
        if s["status"] == "ended":
            desc += " Adventure ended (0 HP)."
        m=outcome(kind,roll,modifier,success,desc);m["target"]=difficulty;return s,m
    s,m = world.resolve(state,seed,turn,kind,difficulty=difficulty)
    if kind == "rest" and m["success"]:
        s["stamina"] = s["max_stamina"]
        m["summary"] += " Stamina restored."
    if m["success"] and kind in ("travel","challenge","investigate") and s["status"] == "active" and len(s["defeated"]) < 20:
        m["allowed_events"] = [*m["allowed_events"],"encounter"]
    return s,m

def parse_output(raw):
    value = engine.strict_loads(raw)
    if isinstance(value,dict) and isinstance(value.get("event"),dict) and value["event"].get("kind") == "encounter":
        event = value["event"]
        if set(event) != {"kind","target","detail"}:
            raise ValueError("Invalid encounter event.")
        name = engine.text(event["target"],"Opponent",1,80)
        detail = engine.text(event["detail"],"Encounter description",1,120)
        result = world.parse_output(json.dumps({**value,"event":{"kind":"none","target":"","detail":""}}))
        result["event"] = {"kind":"encounter","target":name,"detail":detail}
        return result
    return world.parse_output(raw)

def apply_event(state, mechanics, event):
    if event["kind"] == "encounter":
        s = copy.deepcopy(state)
        if "encounter" not in mechanics["allowed_events"] or s["encounter"] or len(s["defeated"]) >= 20:
            return s,"Encounter is not permitted by this action/outcome."
        name=event["target"]
        if any(x["name"].casefold()==name.casefold() for x in s["defeated"]):
            return s,"This opponent was already defeated."
        maximum=6+2*(s["level"]-1)
        s["encounter"]={"name":name,"description":event["detail"],"hp":maximum,"max_hp":maximum,"started_turn":s["turn"],"location":s["location"]}
        return s,None
    s,error = world.apply_event(state,mechanics,event)
    if error is None and event["kind"] == "quest_progress":
        old = world.find_named(state["quests"],"title",event["target"])
        new = world.find_named(s["quests"],"title",event["target"])
        if old and new and old["status"] != "completed" and new["status"] == "completed":
            advance(s,2)
    return s,error

def prompt_payload(campaign,branch,action,mechanics,state):
    system,raw = world.prompt_payload(campaign,branch,action,mechanics,state)
    val=json.loads(raw);val["rules"]=RULES_VERSION
    system += (" Combat state is authoritative. Never alter HP, stamina, healing draughts, level, XP or opponent HP. "
               "When encounter is explicitly allowed, target is a new opponent name, detail its non-graphic description. "
               "The engine decides opponent HP and fight/guard/flee/heal results. During an encounter do not invent damage or other events. "
               "A blocked action changes no state; narrate that accurately.")
    return system,json.dumps(val,ensure_ascii=False)

def demo_response(campaign,branch,action,mechanics,state):
    if action["kind"]=="challenge" and "encounter" in mechanics["allowed_events"] and state["turn"]%2==1:
        return json.dumps({"narrative":"[DEMO] A sentinel confronts the adventurer. "+mechanics["summary"],"choices":["Fight the sentinel","Guard and assess its movements"],"event":{"kind":"encounter","target":f"Sentinel {state['turn']}","detail":"A watchful armoured guardian."}})
    if action["kind"] in COMBAT_ACTIONS or branch["state"].get("encounter"):
        return json.dumps({"narrative":"[DEMO] "+mechanics["summary"],"choices":["Assess the surroundings","Choose the next action"],"event":{"kind":"none","target":"","detail":""}})
    return world.demo_response(campaign,branch,action,mechanics,state)

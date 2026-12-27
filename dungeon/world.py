"""Lantern Rules v2: bounded persistent characters, NPCs, quests and world facts."""
from __future__ import annotations
import copy
import json
from . import engine

RULES_VERSION = "lantern-rules-v2"
ARCHETYPES = {
    "investigator": {"label": "Investigator", "attributes": {"wits": 2, "presence": 1, "agility": 1, "might": 2}},
    "scout": {"label": "Scout", "attributes": {"wits": 2, "presence": 0, "agility": 3, "might": 1}},
    "diplomat": {"label": "Diplomat", "attributes": {"wits": 1, "presence": 3, "agility": 1, "might": 1}},
    "guardian": {"label": "Guardian", "attributes": {"wits": 1, "presence": 1, "agility": 1, "might": 3}},
}
DEFAULT_NAME = "Rowan"
DEFAULT_APPEARANCE = "A travelling investigator wearing a weathered forest-green cloak, practical leather gear, with a brass lantern and rope."
DEFAULT_QUEST = {"title": "The missing travellers", "objective": "Discover why the lanterns went out and what happened to the missing travellers."}
EVENTS = ("none", "clue", "location", "item", "npc", "relationship", "quest", "quest_progress", "world_fact")
SUCCESS_EVENTS = {
    "investigate": ["clue", "quest_progress", "world_fact"],
    "talk": ["clue", "npc", "relationship", "quest", "quest_progress"],
    "travel": ["location", "npc", "world_fact"],
    "challenge": ["item", "quest_progress", "world_fact"],
}
MAX_NPCS, MAX_QUESTS, MAX_PLACES, MAX_WORLD_FACTS = 12, 6, 20, 20
QUEST_STEPS = 3

def character(payload):
    name = engine.text(payload.get("character_name", DEFAULT_NAME), "Character name", 1, 80)
    archetype = payload.get("archetype", "investigator")
    if not isinstance(archetype, str) or archetype not in ARCHETYPES:
        raise ValueError("Choose a supported archetype.")
    appearance = engine.text(payload.get("appearance", DEFAULT_APPEARANCE), "Appearance", 1, 600)
    return {"name": name, "archetype": archetype, "appearance": appearance,
            "attributes": copy.deepcopy(ARCHETYPES[archetype]["attributes"])}

def npc(name, description, location, turn=0):
    return {"name": name, "description": description, "location": location,
            "trust": 0, "last_seen_turn": turn, "interactions": 0, "notes": []}

def quest(title, objective, turn=0):
    return {"title": title, "objective": objective, "target": QUEST_STEPS,
            "progress": 0, "status": "active", "created_turn": turn, "evidence": []}

def blueprint(payload, scenario, location):
    default = scenario == engine.DEFAULT_SCENARIO
    q_title = engine.text(payload.get("quest_title") or (DEFAULT_QUEST["title"] if default else "Explore the mystery"), "Quest title", 1, 80)
    objective = engine.text(payload.get("quest_objective") or (DEFAULT_QUEST["objective"] if default else "Investigate the scenario and pursue its central objective."), "Quest objective", 1, 240)
    seeded = []
    raw_name, raw_role = payload.get("npc_name", ""), payload.get("npc_description", "")
    if raw_name or raw_role:
        seeded.append(npc(engine.text(raw_name, "NPC name", 1, 80),
                          engine.text(raw_role, "NPC description", 1, 160), location))
    elif default:
        seeded = [npc("Mara", "The miller; heard a bell beneath the old bridge.", "Mill"),
                  npc("Iven", "A nervous watchkeeper guarding a sealed message.", "Village crossroads")]
    return {"npcs": seeded, "quests": [quest(q_title, objective)], "places": [location], "world_facts": []}

def initial_state(location, hero, starting_world):
    return {**engine.initial_state(location), "character": copy.deepcopy(hero),
            **copy.deepcopy(starting_world)}

def resolve(state, seed, turn, kind, difficulty=11):
    attributes = state["character"]["attributes"]
    modifiers = {"investigate": attributes["wits"], "talk": attributes["presence"],
                 "travel": attributes["agility"], "challenge": attributes["might"]}
    s, m = engine.resolve(state, seed, turn, kind, modifiers=modifiers, difficulty=difficulty)
    m.pop("allowed_event", None)
    m["allowed_events"] = SUCCESS_EVENTS.get(kind, []) if m["success"] and s["status"] == "active" else []
    # 'none' is always allowed; dice mechanics and HP are unchanged from v1.
    return s, m

SCHEMA = copy.deepcopy(engine.SCHEMA)
SCHEMA["properties"]["event"] = {
    "type": "object", "additionalProperties": False, "required": ["kind", "target", "detail"],
    "properties": {"kind": {"type": "string", "enum": list(EVENTS)},
                   "target": {"type": "string", "maxLength": 80},
                   "detail": {"type": "string", "maxLength": 120}}
}

def parse_output(raw):
    value = engine.strict_loads(raw)
    if not isinstance(value, dict) or set(value) != {"narrative", "choices", "event"}:
        raise ValueError("Unexpected response fields.")
    event = value["event"]
    if not isinstance(event, dict) or set(event) != {"kind", "target", "detail"} or event.get("kind") not in EVENTS:
        raise ValueError("Invalid world event.")
    kind = event["kind"]
    named = kind in ("npc", "relationship", "quest", "quest_progress")
    target = engine.text(event["target"], "Event target", 1 if named else 0, 80)
    detail = engine.text(event["detail"], "Event detail", 0 if kind == "none" else 1, 120)
    if (not named and target) or (kind == "none" and detail):
        raise ValueError("Unexpected event target or detail.")
    result = engine.parse_output(json.dumps({**value, "event": {"kind": "none", "detail": ""}}))
    return {**result, "event": {"kind": kind, "target": target, "detail": detail}}

def find_named(rows, key, name):
    return next((row for row in rows if row[key].casefold() == name.casefold()), None)

def apply_event(state, mechanics, event):
    s = copy.deepcopy(state)
    kind, target, detail = event["kind"], event["target"], event["detail"]
    if kind == "none":
        return s, None
    if kind not in mechanics["allowed_events"]:
        return s, f"Event {kind} is not permitted by this action/outcome."
    if kind in ("clue", "location", "item"):
        existing = next((p for p in s["places"] if p.casefold() == detail.casefold()), None) if kind == "location" else None
        if kind == "location" and not existing and len(s["places"]) >= MAX_PLACES:
            return s, "Visited location limit reached."
        s, error = engine.apply_event(s, {**mechanics, "allowed_event": kind}, {"kind": kind, "detail": existing or detail})
        if not error and kind == "location" and not existing:
            s["places"].append(detail)
        return s, error
    if kind == "world_fact":
        if len(s["world_facts"]) >= MAX_WORLD_FACTS:
            return s, "World fact limit reached."
        if detail.casefold() in {v.casefold() for v in s["world_facts"]}:
            return s, "Duplicate world fact."
        s["world_facts"].append(detail)
    elif kind == "npc":
        if find_named(s["npcs"], "name", target):
            return s, "NPC already exists; use a relationship event instead."
        if len(s["npcs"]) >= MAX_NPCS:
            return s, "NPC limit reached."
        s["npcs"].append(npc(target, detail, s["location"], s["turn"]))
    elif kind == "relationship":
        person = find_named(s["npcs"], "name", target)
        if not person:
            return s, "Unknown NPC."
        if person["location"].casefold() != s["location"].casefold():
            return s, "NPC is not at the current location."
        if person["trust"] >= 3:
            return s, "NPC trust already at maximum."
        person["trust"] += 1
        person["last_seen_turn"] = s["turn"]
        person["interactions"] += 1
        person["notes"].append(detail)
    elif kind == "quest":
        if find_named(s["quests"], "title", target):
            return s, "Quest already exists."
        if len(s["quests"]) >= MAX_QUESTS:
            return s, "Quest limit reached."
        s["quests"].append(quest(target, detail, s["turn"]))
    elif kind == "quest_progress":
        q = find_named(s["quests"], "title", target)
        if not q or q["status"] != "active":
            return s, "Unknown or completed quest."
        if detail.casefold() in {v.casefold() for v in q["evidence"]}:
            return s, "Duplicate quest evidence."
        q["evidence"].append(detail)
        q["progress"] += 1
        if q["progress"] >= q["target"]:
            q["status"] = "completed"
    return s, None

def prompt_payload(campaign, branch, action, mechanics, state):
    system, raw = engine.prompt_payload(campaign, branch, action, mechanics, state)
    system = system.replace("the allowed event kind", "one of the allowed_events")
    system += (
        " The character, attributes, NPCs, quests, visited places and world facts are persistent engine state. "
        "Return event as {kind,target,detail}. For clue, location, item, world_fact leave target empty; "
        "detail describes the new fact, place or item. For npc, target is a new name and detail is a role/personality; "
        "the NPC appears at the player's current location. For relationship, target must name an existing NPC at the current location; "
        "detail gives the reason for one trust improvement. For quest, target is a new title and detail its objective. "
        "For quest_progress, target must be an existing active quest title and detail is distinct evidence for one progress step. "
        "For none, target and detail are both empty. Never invent automatic state changes, or assert a quest is complete before the engine records it."
    )
    value = json.loads(raw)
    value["rules"] = RULES_VERSION
    return system, json.dumps(value, ensure_ascii=False)

def demo_response(campaign, branch, action, mechanics, state):
    event = {"kind": "none", "target": "", "detail": ""}
    allowed = mechanics["allowed_events"]
    t = state["turn"]
    active_quest = next((q for q in state["quests"] if q["status"] == "active"), None)
    if "quest_progress" in allowed and active_quest and t % 2 == 0:
        event = {"kind": "quest_progress", "target": active_quest["title"], "detail": f"Demo evidence from turn {t}"}
    elif action["kind"] == "talk" and "npc" in allowed:
        person = next((p for p in state["npcs"] if p["location"].casefold() == state["location"].casefold() and p["trust"] < 3), None)
        event = {"kind": "relationship", "target": person["name"], "detail": "A courteous conversation improves trust."} if person else {
            "kind": "npc", "target": f"Wanderer {t}", "detail": "A curious local traveller."}
    elif allowed:
        kind = allowed[0]
        detail = {"clue": f"Weathered sign, turn {t}", "item": f"Curious token, turn {t}", "location": f"Nearby passage, turn {t}"}.get(kind, f"World fact, turn {t}")
        event = {"kind": kind, "target": "", "detail": detail}
    narration = f"[DEMO] At {branch['state']['location']}, the scene responds to your action. {mechanics['summary']} This scripted turn illustrates the engine, not a language model."
    return json.dumps({"narrative": narration, "choices": ["Look for more clues", "Speak to someone nearby"], "event": event})

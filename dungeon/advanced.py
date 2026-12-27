"""Lantern Rules v4: persistent world, economy, equipment and retrieval memory."""
from __future__ import annotations
import copy
import hashlib
import json
import re
from . import engine, world, combat

RULES_VERSION = "lantern-rules-v4"
ACTIONS = (*combat.ACTIONS, "buy", "sell", "equip", "routine")
TRADE = ("buy", "sell", "equip")
EXTRA_EVENTS = ("npc_goal", "npc_move", "merchant")
SCHEMA = copy.deepcopy(combat.SCHEMA)
SCHEMA["properties"]["event"]["properties"]["kind"]["enum"] += list(EXTRA_EVENTS)
EQUIPMENT = {
    "travel_blade": {"name":"Travel blade","slot":"weapon","rarity":"Common","price":3,"power":0},
    "travel_coat": {"name":"Travel coat","slot":"armor","rarity":"Common","price":3,"power":0},
    "steel_sabre": {"name":"Steel sabre","slot":"weapon","rarity":"Uncommon","price":8,"power":1},
    "moonsteel_edge": {"name":"Moonsteel edge","slot":"weapon","rarity":"Rare","price":16,"power":2},
    "padded_jack": {"name":"Padded jack","slot":"armor","rarity":"Uncommon","price":7,"power":1},
    "warded_coat": {"name":"Warded coat","slot":"armor","rarity":"Rare","price":15,"power":2},
    "draught": {"name":"Healing draught","slot":"consumable","rarity":"Common","price":4,"power":0},
    "ration": {"name":"Trail ration","slot":"consumable","rarity":"Common","price":2,"power":0},
}
PERSONALITIES = ("observant and reserved","warm but cautious","direct and pragmatic","curious and restless","patient and principled")

def difficulty(value):
    if value not in ("fixed","adaptive"):
        raise ValueError("Choose fixed or adaptive difficulty.")
    return value

def decorate_npc(person):
    digest=hashlib.sha256(person["name"].casefold().encode()).digest()[0]
    person.update(personality=PERSONALITIES[digest%len(PERSONALITIES)],
                  goal="Pursue their own interests: "+person["description"][:120],
                  mood="neutral", activity="Attending to local affairs", goal_progress=0)
    return person

def initial_state(location,hero,starting_world,mode="adaptive"):
    s=combat.initial_state(location,hero,starting_world)
    s.update(coins=12,gear=["travel_blade","travel_coat"],equipped={"weapon":"travel_blade","armor":"travel_coat"},
             merchants=[{"name":"Supply exchange","location":location,"description":"A starting supply exchange."}],
             difficulty=mode,clock=0,reputation=0,routes=[],journal=[],memory=[])
    for p in s["npcs"]:decorate_npc(p)
    s["memory"].append({"turn":0,"kind":"start","detail":location})
    return s

def target(s):
    if s["difficulty"]=="fixed":return 11
    return max(9,min(14,11+min(3,s["level"]-1)-(1 if s["hp"]*3<=s["max_hp"] else 0)))

def record(s,kind,detail,target_name=""):
    entry={"turn":s["turn"],"kind":kind,"target":target_name,"detail":detail[:240]}
    s["journal"].append(entry);s["journal"]=s["journal"][-30:]
    s["memory"].append(entry);s["memory"]=s["memory"][:1]+s["memory"][-149:] if len(s["memory"])>150 else s["memory"]

def tick(s):
    s["clock"]+=1
    for p in s["npcs"]:
        p["mood"]="friendly" if p["trust"]>=2 else "wary" if p["trust"]==0 and s["reputation"]<0 else "neutral"
        if s["clock"]%3==0:
            previous=p["goal_progress"]
            p["goal_progress"]=min(3,previous+1)
            p["activity"]=("Considering their goal","Gathering information","Acting on their plans","Awaiting consequences")[p["goal_progress"]]
            if p["goal_progress"]!=previous:
                # The world evolves even when the player is elsewhere.
                record(s,"npc_activity",p["activity"],p["name"])

def trade(s,kind,item_id):
    item=EQUIPMENT.get(item_id)
    if not item:return combat.outcome(kind,summary="Choose a valid item.")
    if s["encounter"]:return combat.outcome(kind,summary="Trading/equipping is unavailable during an encounter.")
    if kind=="equip":
        if item_id not in s["gear"] or item["slot"] not in ("weapon","armor"):
            return combat.outcome(kind,summary="That equipment is not owned.")
        s["equipped"][item["slot"]]=item_id
        text=f"Equipped {item['name']}."
    else:
        if not any(p["location"].casefold()==s["location"].casefold() for p in s["merchants"]):
            return combat.outcome(kind,summary="No supply exchange or merchant at this location.")
        if kind=="buy":
            if s["coins"]<item["price"]:return combat.outcome(kind,summary="Insufficient coins.")
            if item["slot"]!="consumable" and item_id in s["gear"]:return combat.outcome(kind,summary="Equipment already owned.")
            key="healing_draughts" if item_id=="draught" else "supplies"
            if item["slot"]=="consumable" and s[key]>=8:return combat.outcome(kind,summary="Consumable capacity reached.")
            s["coins"]-=item["price"]
            if item["slot"]=="consumable":s[key]+=1
            else:s["gear"].append(item_id)
            text=f"Bought {item['name']} for {item['price']} coins."
        else:
            if item["slot"]=="consumable" or item_id not in s["gear"] or item_id in s["equipped"].values():
                return combat.outcome(kind,summary="Only unequipped owned gear can be sold.")
            s["gear"].remove(item_id);value=max(1,item["price"]//2);s["coins"]=min(999,s["coins"]+value)
            text=f"Sold {item['name']} for {value} coins."
    record(s,kind,text)
    return combat.outcome(kind,success=True,summary=text)

def resolve(state,seed,turn,kind,item_id=None):
    if kind not in ACTIONS or type(seed) is not int or type(turn) is not int or turn!=state["turn"]+1:
        raise ValueError("Invalid action or turn.")
    if kind=="routine":
        s=copy.deepcopy(state);s["turn"]=turn
        blocked=s["status"]!="active" or bool(s["encounter"])
        m=combat.outcome(kind,success=not blocked,summary="No check needed." if not blocked else "Routine action blocked during an encounter or ended adventure.")
    elif kind in TRADE:
        s=copy.deepcopy(state);s["turn"]=turn
        m=trade(s,kind,item_id) if s["status"]=="active" else combat.outcome(kind,summary="Adventure already ended.")
    else:
        weapon=EQUIPMENT[state["equipped"]["weapon"]]["power"]
        armor=EQUIPMENT[state["equipped"]["armor"]]["power"]
        s,m=combat.resolve(state,seed,turn,kind,difficulty=target(state),attack_bonus=weapon,armor=armor)
        if len(s["defeated"])>len(state["defeated"]):
            s["coins"]=min(999,s["coins"]+3);s["reputation"]=min(20,s["reputation"]+1)
            m["summary"]+=" Earned 3 coins."
            record(s,"encounter_won",s["defeated"][-1]["name"])
        if m["success"] and kind=="talk" and not s["encounter"]:
            m["allowed_events"]=[*m["allowed_events"],"npc_goal","npc_move","merchant"]
        if m["success"] and kind=="travel" and not s["encounter"]:
            m["allowed_events"]=[*m["allowed_events"],"npc_move","merchant"]
    if s["status"]=="active":tick(s)
    return s,m

def parse_output(raw):
    value=engine.strict_loads(raw)
    if isinstance(value,dict) and isinstance(value.get("event"),dict) and value["event"].get("kind") in EXTRA_EVENTS:
        event=value["event"]
        if set(event)!={"kind","target","detail"}:raise ValueError("Invalid world event.")
        result=combat.parse_output(json.dumps({**value,"event":{"kind":"none","target":"","detail":""}}))
        result["event"]={"kind":event["kind"],"target":engine.text(event["target"],"NPC or merchant",1,80),
                         "detail":engine.text(event["detail"],"Event detail",1,120)}
        return result
    return combat.parse_output(raw)

def apply_event(state,mechanics,event):
    kind=event["kind"]
    if kind in EXTRA_EVENTS:
        s=copy.deepcopy(state)
        if kind not in mechanics["allowed_events"]:return s,"Event not permitted."
        person=world.find_named(s["npcs"],"name",event["target"])
        if kind=="merchant":
            if len(s["merchants"])>=12 or any(p["location"].casefold()==s["location"].casefold() for p in s["merchants"]):
                return s,"A supply exchange already exists here or the limit was reached."
            s["merchants"].append({"name":event["target"],"location":s["location"],"description":event["detail"]})
        elif not person:
            return s,"Unknown NPC."
        elif kind=="npc_goal":
            if person["location"].casefold()!=s["location"].casefold():return s,"NPC not here."
            if person["goal"].casefold()==event["detail"].casefold():return s,"Goal unchanged."
            person["goal"]=event["detail"];person["goal_progress"]=0;person["activity"]="Considering their new goal"
        elif kind=="npc_move":
            place=next((x for x in s["places"] if x.casefold()==event["detail"].casefold()),None)
            if not place or place.casefold()==person["location"].casefold():return s,"NPC must move to a known different location."
            person["location"]=place;person["activity"]="Travelling to "+place
        record(s,kind,event["detail"],event["target"])
        return s,None
    s,error=combat.apply_event(state,mechanics,event)
    if error or kind=="none":return s,error
    if kind=="npc":decorate_npc(s["npcs"][-1])
    if kind=="location":
        s["routes"].append({"from":state["location"],"to":s["location"],"turn":s["turn"]})
    if kind=="quest_progress" and any(q["status"]=="completed" and not any(old["title"]==q["title"] and old["status"]=="completed" for old in state["quests"]) for q in s["quests"]):
        s["coins"]=min(999,s["coins"]+5);s["reputation"]=min(20,s["reputation"]+2)
        record(s,"reward","Completed quest reward: 5 coins")
    if kind=="relationship":
        p=world.find_named(s["npcs"],"name",event["target"])
        p["mood"]="friendly" if p["trust"]>=2 else "receptive"
    record(s,kind,event["detail"],event["target"])
    return s,None

def retrieve(state,action,limit=12):
    """Keep opening anchor and oldest relevant fact plus semantic-free word-overlap retrieval."""
    rows=state["memory"];words=set(re.findall(r"\w+",action.casefold()))
    if len(rows)<=limit:return rows
    anchors={0,1,len(rows)-1}
    ranked=sorted(range(len(rows)),key=lambda i:(len(words & set(re.findall(r"\w+",(rows[i]["detail"]+" "+rows[i].get("target","")).casefold()))),rows[i]["turn"]),reverse=True)
    for i in ranked:
        if len(anchors)>=limit:break
        anchors.add(i)
    return [rows[i] for i in sorted(anchors)]

def compact_state(state):
    # Avoid duplicating the full save and memory in the prompt.
    s={k:v for k,v in state.items() if k not in ("memory","journal","routes","defeated")}
    s["defeated_count"]=len(state["defeated"])
    s["gear_catalog"]={k:EQUIPMENT[k] for k in state["gear"]}
    return s

def prompt_payload(campaign,branch,action,mechanics,state):
    system,_=combat.prompt_payload(campaign,branch,action,mechanics,state)
    system+=(" Economy, equipment, dynamic difficulty, clock, and NPC goals are controlled by the engine. "
             "Only narrate the resolved effects. npc_goal sets an existing present NPC's goal; npc_move moves a known NPC to a visited place; "
             "merchant establishes one supply exchange at the current location. Use explicit events only if allowed. "
             "Use the retrieved memory and recent turns to preserve continuity. Do not invent player speech or actions.")
    recent=[{"turn":r["turn"],"action":r["action"],"narrative":r["narrative"][:350],"accepted_event":r["accepted_event"]} for r in branch["history"][-4:]]
    val={"rules":RULES_VERSION,"scenario":campaign["scenario"],"player_action":action,"resolved_engine_state":compact_state(state),
         "resolved_outcome":mechanics,"long_term_memory":retrieve(state,action["text"]),"recent_turns":recent}
    return system,json.dumps(val,ensure_ascii=False)

def demo_response(campaign,branch,action,mechanics,state):
    if action["kind"] in TRADE:
        return json.dumps({"narrative":"[FIXTURE] "+mechanics["summary"],"choices":["Inspect supplies","Continue the journey"],"event":{"kind":"none","target":"","detail":""}})
    return combat.demo_response(campaign,branch,action,mechanics,state)

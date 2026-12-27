"""Original single-player level-1 Fighter adventure, using SRD 5.2.1 mechanics.

This work includes material from the System Reference Document 5.2.1 (“SRD 5.2.1”)
by Wizards of the Coast LLC, available at https://www.dndbeyond.com/srd.
The SRD 5.2.1 is licensed under the Creative Commons Attribution 4.0
International License, available at https://creativecommons.org/licenses/by/4.0/legalcode.
"""
from __future__ import annotations
import copy
import hashlib
import json
from . import engine, world

RULES_VERSION = "srd-fighter-v1"
ABILITIES = ("STR", "DEX", "CON", "INT", "WIS", "CHA")
SKILLS = {
    "Acrobatics":"DEX", "Animal Handling":"WIS", "Arcana":"INT", "Athletics":"STR",
    "Deception":"CHA", "History":"INT", "Insight":"WIS", "Intimidation":"CHA",
    "Investigation":"INT", "Medicine":"WIS", "Nature":"INT", "Perception":"WIS",
    "Performance":"CHA", "Persuasion":"CHA", "Religion":"INT", "Sleight of Hand":"DEX",
    "Stealth":"DEX", "Survival":"WIS",
}
PROFICIENT = ("Athletics", "Intimidation", "Perception", "Survival", "Insight")
WEAPONS = {
    "longsword": {"name":"Longsword", "dice":1, "sides":8, "mastery":"Sap", "ac":19},
    "shortsword": {"name":"Shortsword", "dice":1, "sides":6, "mastery":"Vex", "ac":19},
    "greatsword": {"name":"Greatsword", "dice":2, "sides":6, "mastery":"Graze", "ac":17},
}
ACTIONS = ("check", "save", "initiative", "attack", "dodge", "second_wind", "short_rest",
           "long_rest", "death_save", "recover", "routine", "prepare", "move")
ROLL_ACTIONS = ("check", "save", "initiative", "attack", "death_save")
DEFAULT_APPEARANCE = "An adult veteran fighter in worn chain mail with a practical sword, travel pack and muted russet cloak."
SCENARIOS = [
    {"title":"The Bell Beneath the Ice","location":"Frozen ferry crossing","scenario":"A bell rings beneath a frozen river. A missing ferryman's lantern glows through the ice. A lone figure watches from the far bank. You are a veteran fighter hired to find the ferryman before nightfall."},
    {"title":"The Last Ember of Redwatch","location":"Redwatch gate","scenario":"A remote mountain fort sends up a single red flare. Its gates stand open and cold hearths line the yard. A wounded messenger asks you to retrieve a stolen dispatch from the ruins."},
    {"title":"The Orchard of Ash","location":"Abandoned orchard","scenario":"Every tree in the valley has shed silver leaves overnight. A farmer offers shelter if you investigate the tracks leading into the old irrigation tunnels. Someone is moving in the mist."},
    {"title":"The Tideglass Vault","location":"Cliffside lighthouse","scenario":"A lighthouse keeper has vanished just before a violent tide. A sealed hatch rattles under the tower. You arrive with a letter promising payment for recovering a brass navigation key."},
    {"title":"The Silent Caravan","location":"Salt road","scenario":"A merchant convoy lies abandoned on a lonely salt road. Its wagons are intact, but the travelers are gone. Fresh bootprints lead toward an overturned milestone and a rocky ravine."},
    {"title":"The Copper Mask","location":"Market at dusk","scenario":"A masked courier slips a broken seal into your hand and disappears into the crowd. A watch patrol blocks the bridge. You must learn who forged the seal before the city gates close."},
    {"title":"The Broken Aqueduct","location":"Old aqueduct","scenario":"Water has stopped flowing into a hill town. You climb to the aqueduct and find a barricade built across the channel. A nervous apprentice is hiding beneath an arch."},
    {"title":"The Lantern at Hollowfen","location":"Marsh causeway","scenario":"A lantern drifts through a marsh despite the still air. The village elder asks you to rescue a missing guide. A rope bridge and an abandoned tollhouse are the only visible paths."},
]

def mod(score):
    return (score-10)//2

def character(payload):
    name=engine.text(payload.get("character_name","Rowan"),"Character name",1,80)
    appearance=engine.text(payload.get("appearance",DEFAULT_APPEARANCE),"Appearance",1,600)
    weapon=payload.get("weapon","longsword")
    if not isinstance(weapon,str) or weapon not in WEAPONS: raise ValueError("Choose a Fighter weapon.")
    scores=dict(zip(ABILITIES,(17,13,15,8,12,10)))
    return {"name":name,"archetype":"fighter","class":"Fighter","species":"Human","background":"Soldier",
            "appearance":appearance,"level":1,"scores":scores,"attributes":{a:mod(v) for a,v in scores.items()},
            "proficiency":2,"skills":list(PROFICIENT),"saving_throws":["STR","CON"],
            "fighting_style":"Defense","feats":["Savage Attacker","Tough"],
            "weapon_masteries":list(WEAPONS),"weapon":weapon,"max_hp":14}

def initial_state(location,hero,blueprint):
    return {"location":engine.text(location,"Location",1,120),"turn":0,"status":"active","clues":[], **copy.deepcopy(blueprint), "character":copy.deepcopy(hero),
            "hp":hero["max_hp"],"max_hp":hero["max_hp"],"weapon":hero["weapon"],"ac":WEAPONS[hero["weapon"]]["ac"],
            "inventory":["Chain mail","Shield","Longsword","Shortsword","Greatsword","Explorer's pack"],
            "second_wind":2,"hit_dice":1,"encounter":None,"death_successes":0,"death_failures":0,
            "stable":False,"elapsed_seconds":0,"last_long_rest":None,"defeated":[]}

def validate_action(payload):
    kind=payload.get("kind")
    if kind not in ACTIONS: raise ValueError("Unknown Fighter action.")
    a={"kind":kind,"text":engine.text(payload.get("text"),"Player action",1,600)}
    if kind in ("check","save"):
        ability=payload.get("ability","STR")
        skill=payload.get("skill","") if kind=="check" else ""
        dc=payload.get("dc",15)
        if not isinstance(ability,str) or not isinstance(skill,str) or ability not in ABILITIES or skill not in ("",*SKILLS) or type(dc) is not int or not 1<=dc<=30:
            raise ValueError("Choose a valid ability, skill and DC (1–30).")
        a.update(ability=SKILLS.get(skill,ability),skill=skill,dc=dc)
    if kind in ("check","save","attack"):
        advantage=payload.get("advantage","normal")
        if advantage not in ("normal","advantage","disadvantage"):raise ValueError("Invalid roll mode.")
        a["advantage"]=advantage
    if kind=="initiative":
        a["foe_name"]=engine.text(payload.get("foe_name") or "Armed raider","Opponent",1,60)
    if kind=="prepare":
        if not isinstance(payload.get("weapon"),str) or payload.get("weapon") not in WEAPONS:raise ValueError("Choose a mastered weapon.")
        a["weapon"]=payload["weapon"]
    if kind=="attack":
        bonus=payload.get("second_wind",False)
        if type(bonus) is not bool:raise ValueError("Invalid bonus action.")
        a["second_wind"]=bonus
    return a

def blocked(state, action):
    k=action["kind"]
    if state["status"]!="active":return "Adventure ended."
    if state["hp"]==0:
        if k=="death_save" and not state["stable"]:return None
        if k=="recover" and state["stable"]:return None
        return "Unconscious; no actions available." if not state["stable"] else "Stable but unconscious; assistance is required."
    if k in ("death_save","recover"):return "This action requires unconsciousness at 0 HP."
    if state["encounter"] and k not in ("attack","dodge","second_wind"):return "Combat is active; attack, dodge or use Second Wind."
    if not state["encounter"] and k in ("attack","dodge"):return "Start initiative before taking a combat action."
    if k=="second_wind" and not state["second_wind"]:return "No Second Wind uses left."
    if k=="attack" and action.get("second_wind") and not state["second_wind"]:return "No Second Wind uses left."
    if k=="long_rest" and state["last_long_rest"] is not None and state["elapsed_seconds"]+28800-state["last_long_rest"]<86400:
        return "A long rest cannot finish within 24 hours of the previous one."
    return None

def requires_roll(state,action):
    return action["kind"] in ROLL_ACTIONS and not blocked(state,action)

def roll_label(state,action):
    kind=action["kind"];hero=state["character"];mods=hero["attributes"]
    if kind=="initiative":return f"Initiative · DEX {mods['DEX']:+d}"
    if kind=="death_save":return "Death saving throw · DC 10"
    if kind=="attack":return f"{WEAPONS[state['weapon']]['name']} attack · {mods['STR']+hero['proficiency']:+d} vs AC {state['encounter']['ac']}"
    skill=action.get("skill","");ability=action["ability"]
    trained=skill in hero["skills"] if kind=="check" else ability in hero["saving_throws"]
    bonus=mods[ability]+(hero["proficiency"] if trained else 0)
    mode=action.get("advantage","normal")
    return f"{skill or ability} {'save' if kind=='save' else 'check'} · {bonus:+d} vs DC {action['dc']}"+(f" · {mode}" if mode!="normal" else "")

def rng(seed,turn,label,sides):
    return int.from_bytes(hashlib.sha256(f"{RULES_VERSION}:{seed}:{turn}:{label}".encode()).digest()[:8],"big")%sides+1

def d20(seed,turn,mode="normal",label="player"):
    first=engine.die(seed,turn) if label=="player" else rng(seed,turn,label+":first",20)
    rolls=[first] if mode=="normal" else [first,rng(seed,turn,label+":second",20)]
    return rolls, max(rolls) if mode=="advantage" else min(rolls)

def damage_dice(seed,turn,count,sides,label):
    return [rng(seed,turn,f"{label}:{i}",sides) for i in range(count)]

def resolve(state,seed,turn,kind,action=None):
    a=validate_action(action or {"kind":kind,"text":kind})
    s=copy.deepcopy(state)
    s["turn"]=turn
    hero=s["character"]; mods=hero["attributes"]; pb=hero["proficiency"]
    m={"kind":kind,"roll":None,"modifier":None,"target":None,"success":False,"summary":"","allowed_events":[],"details":[]}
    def note(message):m["details"].append(message)
    def finish(success):
        m["success"]=success
        m["summary"]=" ".join(m["details"])
        return s,m
    reason=blocked(state,a)
    if reason:
        note(reason);return finish(False)
    s["elapsed_seconds"]+=6 if s["encounter"] or kind=="initiative" else 0 if kind in ("short_rest","long_rest","recover") else 60
    def player_roll(bonus,target,mode="normal"):
        rolls,value=d20(seed,turn,mode)
        m.update(roll=rolls[0],rolls=rolls,selected_roll=value,modifier=bonus,total=value+bonus,target=target,advantage=mode)
        return value
    def wind():
        die=rng(seed,turn,"second-wind",10)
        before=s["hp"];s["hp"]=min(s["max_hp"],before+die+1);s["second_wind"]-=1
        note(f"Second Wind: d10 {die} + 1; recovered {s['hp']-before} HP.")
    def enemy_turn(dodge=False,sap=False):
        foe=s["encounter"]
        if not foe or not s["hp"]:return
        mode="disadvantage" if dodge or sap else "normal"
        rolls,v=d20(seed,turn,mode,"enemy-attack")
        total=v+foe["attack_bonus"]
        hit=v==20 or (v!=1 and total>=s["ac"])
        result={"rolls":rolls,"roll":v,"modifier":foe["attack_bonus"],"total":total,"target":s["ac"],"hit":hit,"damage":0}
        if hit:
            dice=damage_dice(seed,turn,2 if v==20 else 1,6,"enemy-damage")
            damage=sum(dice)+1
            s["hp"]=max(0,s["hp"]-damage)
            result.update(damage=damage,damage_dice=dice,critical=v==20)
            note(f"{foe['name']} hits ({total} vs AC {s['ac']}) for {damage} damage.")
            if s["hp"]==0:
                s.update(death_successes=0,death_failures=0,stable=False)
                note("You fall unconscious. Death saving throws begin.")
        else:note(f"{foe['name']} misses ({total} vs AC {s['ac']}).")
        m["enemy_attack"]=result
    if kind in ("check","save"):
        skill=a.get("skill",""); ability=a["ability"]
        proficiency=skill in hero["skills"] if kind=="check" else ability in hero["saving_throws"]
        bonus=mods[ability]+(pb if proficiency else 0)
        v=player_roll(bonus,a["dc"],a["advantage"])
        passed=v+bonus>=a["dc"]
        note(f"{skill or ability} {'saving throw' if kind=='save' else 'check'}: {v+bonus} vs DC {a['dc']} ({'success' if passed else 'failure'}).")
        if passed and kind=="check":m["allowed_events"]=["clue","location","npc","relationship","quest","quest_progress","world_fact"]
        return finish(passed)
    if kind=="initiative":
        v=player_roll(mods["DEX"],None); enemy=rng(seed,turn,"initiative:enemy",20)+1
        # The GM chooses ties involving monsters; this preset chooses the player.
        first=v+mods["DEX"]>=enemy
        s["encounter"]={"name":a["foe_name"],"description":"A single armed opponent (original test stat block).",
                        "hp":11,"max_hp":11,"ac":13,"attack_bonus":3,"initiative":enemy,"round":1,"vex":False}
        m.update(enemy_initiative=enemy,player_first=first)
        note(f"Initiative: you {v+mods['DEX']}, opponent {enemy}. {'You act first.' if first else 'Opponent acts first.'}")
        if not first:enemy_turn()
        return finish(True)
    if kind=="attack":
        foe=s["encounter"];w=WEAPONS[s["weapon"]]
        if a["second_wind"]:wind()
        mode=a["advantage"]
        if foe["vex"]:mode="normal" if mode=="disadvantage" else "advantage"
        foe["vex"]=False
        v=player_roll(mods["STR"]+pb,foe["ac"],mode)
        hit=v==20 or (v!=1 and m["total"]>=foe["ac"])
        damage=0
        if hit:
            count=w["dice"]*(2 if v==20 else 1)
            first=damage_dice(seed,turn,count,w["sides"],"weapon-damage")
            second=damage_dice(seed,turn,count,w["sides"],"savage-attacker")
            damage=max(sum(first),sum(second))+mods["STR"]
            m.update(damage_dice=first,savage_attacker_dice=second,critical=v==20)
            if w["mastery"]=="Vex":foe["vex"]=True
            note(f"{w['name']} {'critical hit' if v==20 else 'hits'} for {damage} damage.")
        elif w["mastery"]=="Graze":
            damage=mods["STR"];note(f"Miss; Graze deals {damage} damage.")
        else:note(f"{w['name']} misses.")
        m["damage"]=damage
        foe["hp"]=max(0,foe["hp"]-damage)
        if not foe["hp"]:
            s["defeated"].append(foe["name"]);s["encounter"]=None;note("Opponent defeated.")
        else:
            enemy_turn(sap=hit and w["mastery"]=="Sap");foe["round"]+=1
        return finish(hit)
    if kind=="dodge":
        s["encounter"]["vex"]=False;note("Dodge: disadvantage on the opponent's attack.");enemy_turn(dodge=True);s["encounter"]["round"]+=1
        return finish(True)
    if kind=="second_wind":
        wind()
        if s["encounter"]:
            s["encounter"]["vex"]=False;enemy_turn();s["encounter"]["round"]+=1
        return finish(True)
    if kind=="death_save":
        v=player_roll(0,10)
        if v==20:
            s.update(hp=1,death_successes=0,death_failures=0,stable=False);note("Natural 20: regain 1 HP.")
        elif v>=10:
            s["death_successes"]+=1;note("Death save succeeds.")
        else:
            s["death_failures"]+=2 if v==1 else 1;note("Death save fails." if v!=1 else "Natural 1: two failures.")
        if s["death_failures"]>=3:s["status"]="ended";note("The character dies.")
        elif s["death_successes"]>=3:s.update(stable=True,death_successes=0,death_failures=0);note("Stable and unconscious.")
        return finish(v>=10)
    if kind=="recover":
        hours=rng(seed,turn,"stable-recovery",4)
        s["elapsed_seconds"]+=hours*3600;s.update(hp=1,stable=False,death_successes=0,death_failures=0)
        note(f"After {hours} hours, regain 1 HP.")
    elif kind=="move":
        m["allowed_events"]=["location"]
        note("Ordinary movement; no check required.")
    elif kind=="short_rest":
        s["elapsed_seconds"]+=3600
        s["second_wind"]=min(2,s["second_wind"]+1)
        if s["hit_dice"] and s["hp"]<s["max_hp"]:
            result=rng(seed,turn,"hit-die",10)+mods["CON"];before=s["hp"]
            s["hp"]=min(s["max_hp"],before+max(0,result));s["hit_dice"]-=1
            note(f"Spent one Hit Die; recovered {s['hp']-before} HP.")
        note("Short rest: 1 hour; recover one Second Wind use.")
    elif kind=="long_rest":
        s["elapsed_seconds"]+=28800;s.update(hp=s["max_hp"],hit_dice=1,second_wind=2,last_long_rest=s["elapsed_seconds"])
        note("Long rest: 8 hours; restore HP, Hit Dice and Second Wind.")
    elif kind=="prepare":
        s.update(weapon=a["weapon"],ac=WEAPONS[a["weapon"]]["ac"]);note(f"Prepared {WEAPONS[s['weapon']]['name']} outside combat (AC {s['ac']}).")
    else:
        note("Routine action; no check required.")
    return finish(True)

SCHEMA=world.SCHEMA
parse_output=world.parse_output
apply_event=world.apply_event

def prompt_payload(campaign,branch,action,mechanics,state):
    system,prompt=world.prompt_payload(campaign,branch,action,mechanics,state)
    system+=(" This is an original level-1 Fighter game using a limited subset of SRD 5.2.1. "
             "The engine decides all mechanical effects, initiative, enemy actions, death saves, damage and resources. "
             "Never narrate a different mechanical result, grant equipment or start an encounter unless recorded. "
             "A blocked action did not occur. For an active encounter suggest attack, Dodge, or Second Wind if available. "
             "For a conscious character outside combat suggest contextual actions, not a mandatory menu. "
             "If unconscious, suggest a death save only when not stable; if stable, suggest waiting to recover. Never impersonate the player.")
    data=json.loads(prompt);data["rules"]=RULES_VERSION
    return system,json.dumps(data,ensure_ascii=False)

def demo_response(campaign,branch,action,mechanics,state):
    return json.dumps({"narrative":mechanics["summary"],"choices":["Inspect the surroundings","Listen carefully"],"event":{"kind":"none","target":"","detail":""}})

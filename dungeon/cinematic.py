"""Bounded visual storyboards. The GM plans images, never game state."""
import json
from . import engine

MAX_SHOTS = 6
MAX_CAPTION = 48
MAX_DESCRIPTION = 220
SHOT_ROLES = tuple(f"shot-{i}" for i in range(1, MAX_SHOTS + 1))
PLAN_SCHEMA = {
    "type": "array", "minItems": 0, "maxItems": MAX_SHOTS,
    "items": {"type": "object", "additionalProperties": False,
              "required": ["caption", "description"],
              "properties": {
                  "caption": {"type": "string", "minLength": 1, "maxLength": MAX_CAPTION},
                  "description": {"type": "string", "minLength": 1, "maxLength": MAX_DESCRIPTION},
              }},
}

PLAN_INSTRUCTION = (
    " Also return image_plan: an ordered list of 0–6 distinct cinematic shots in THIS turn."
    " This is an image-rich interactive adventure. Prefer illustrating visible moments over skipping them."
    " Choose 1–2 images for small actions or quiet scenes, 3–4 for exploration, dialogue, encounters or discoveries,"
    " and 4–6 for complex combat, dramatic changes or important events."
    " Return [] ONLY when nothing new can be shown, such as a repeated wait in an unchanged room."
    " For example, approaching a goblin and negotiating could use an establishing shot of the approach,"
    " a two-character conversation, a close-up of the goblin's reaction and a final shot of the actual outcome."
    " Different camera angles and meaningful reaction shots can depict the same event without inventing new events."
    " Each has a short English caption (2–5 words) and a concrete visual description"
    " (subject, surroundings, action, camera view; max 220 characters)."
    " Use chronological order. Illustrate what actually happens, not hoped-for successes,"
    " future choices or extra invented events. Keep the hero's appearance and setting consistent. Use exact established names for depicted recurring NPCs; never add a character just for continuity. Use established locations and the current world time."
    " Avoid graphic violence, explicit imagery or visible words. Do not repeat nearly identical shots."
)

def enabled(campaign):
    cfg = campaign.get("illustrations", {})
    return cfg.get("turn_images") == "adaptive" and bool(cfg.get("auto_events"))

def output_limit(concise, planned):
    return (1536 if concise else 1792) if planned else (480 if concise else 640)

def validate_plan(value):
    """Reject malformed/oversized plans without rejecting a valid GM narrative."""
    if not isinstance(value, list) or len(value) > MAX_SHOTS:
        raise ValueError("Invalid image plan.")
    result = []
    seen = set()
    for shot in value:
        if not isinstance(shot, dict) or set(shot) != {"caption", "description"}:
            raise ValueError("Invalid shot.")
        caption = " ".join(engine.text(shot["caption"], "Shot caption", 1, MAX_CAPTION).split())
        description = " ".join(engine.text(shot["description"], "Shot description", 1, MAX_DESCRIPTION).split())
        if description.casefold() in seen:
            raise ValueError("Repeated shot.")
        seen.add(description.casefold())
        result.append({"caption": caption, "description": description})
    return result

def unpack(raw, planned):
    if not planned:
        return raw, None
    response = engine.strict_loads(raw)
    if not isinstance(response, dict):
        raise ValueError("Invalid model response.")
    plan = response.pop("image_plan", None)
    try:
        plan = validate_plan(plan)
    except ValueError:
        plan = None
    return json.dumps(response, ensure_ascii=False), plan

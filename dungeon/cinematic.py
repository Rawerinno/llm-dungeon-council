"""Bounded visual storyboards. The GM plans images, never game state."""
import json
from . import engine

MAX_SHOTS = 4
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
    " Also return image_plan: an ordered list of 0–4 distinct visual moments in THIS turn."
    " You decide the count: [] for no new visual moment, 1 for a simple scene,"
    " 2 for an approach then an interaction, 2–4 only for genuinely distinct major beats."
    " Each has a short English caption (2–5 words) and a concrete visual description"
    " (subject, surroundings, action, camera view; max 220 characters)."
    " Use chronological order. Illustrate what actually happens, not hoped-for successes,"
    " future choices or extra invented events. Keep the hero's appearance and setting consistent."
    " Avoid graphic violence, explicit imagery or visible words. Do not repeat nearly identical shots."
)

def enabled(campaign):
    cfg = campaign.get("illustrations", {})
    return cfg.get("turn_images") == "adaptive" and bool(cfg.get("auto_events"))

def output_limit(concise, planned):
    return (1024 if concise else 1200) if planned else (480 if concise else 640)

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

"""Persistent, project-scoped story state derived from approved plans."""
from __future__ import annotations

from typing import Any


def build_story_state(plan: dict[str, Any]) -> dict[str, Any]:
    scenes = plan.get("scenes", [])
    events = []
    for scene in scenes:
        events.append({
            "scene_number": scene.get("scene_number"),
            "location": scene.get("location", ""),
            "action": scene.get("action", ""),
            "characters": list(scene.get("character_ids", [])),
            "props": list(scene.get("key_props", [])),
            "transition": scene.get("transition", ""),
        })
    return {
        "version": 1,
        "title": plan.get("title", ""),
        "logline": plan.get("logline", ""),
        "current_scene": scenes[-1].get("scene_number") if scenes else None,
        "timeline": events,
        "characters": [c.get("id") for c in plan.get("characters", [])],
        "locations": list(dict.fromkeys(s.get("location", "") for s in scenes if s.get("location"))),
        "continuity_rules": list(plan.get("continuity_rules", [])),
        "world_bible": plan.get("world_bible", {}),
    }

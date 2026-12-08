"""Chunked KIRA planner: one compact story bible plus one request per scene.

Each model response has a bounded output budget. A malformed or truncated scene is retried
by itself; already completed scenes are kept in memory for the duration of this plan call.
"""
from __future__ import annotations

import json
import re
from typing import Any

from .ollama_client import LocalModelError


class KiraStoryPlanner:
    provider_name = "kira_chunked"

    def __init__(self, client: Any, blueprint_tokens: int = 800, scene_tokens: int = 700):
        self.client = client
        self.blueprint_tokens = max(256, min(800, int(blueprint_tokens)))
        self.scene_tokens = max(256, min(800, int(scene_tokens)))

    def chat_json(self, system_prompt: str, user_prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        try:
            context = json.loads(user_prompt)
        except (TypeError, json.JSONDecodeError) as exc:
            raise LocalModelError("POLO could not read its structured planning context.") from exc
        request = context.get("request") if isinstance(context, dict) else None
        if not isinstance(request, dict):
            raise LocalModelError("POLO planning context is missing the request.")
        scene_count = int(request.get("scene_count", 0))
        seconds = int(request.get("seconds_per_scene", 8))
        if not 1 <= scene_count <= 40 or not 1 <= seconds <= 120:
            raise LocalModelError("POLO received an unsupported scene count or duration.")

        repair_findings = str(context.get("review_findings_to_fix", "") or "")[:1800]
        remembered = context.get("remembered_character_canon", [])
        notes = context.get("project_memory_notes", [])
        blueprint = self._build_blueprint(
            request, scene_count, remembered, notes, repair_findings
        )

        scenes: list[dict[str, Any]] = []
        outlines = blueprint["scene_outlines"]
        for index, outline in enumerate(outlines):
            previous = scenes[-1] if scenes else None
            next_outline = outlines[index + 1] if index + 1 < len(outlines) else None
            scene = self._build_scene(
                request=request,
                blueprint=blueprint,
                outline=outline,
                index=index,
                previous=previous,
                next_outline=next_outline,
                repair_findings=repair_findings,
            )
            scenes.append(scene)

        return {
            "title": blueprint["title"],
            "logline": blueprint["logline"],
            "visual_style": str(request.get("visual_style") or blueprint.get("visual_style") or "Roblox-inspired 3D animation"),
            "aspect_ratio": str(request.get("aspect_ratio") or blueprint.get("aspect_ratio") or "9:16"),
            "characters": blueprint["characters"],
            "world_bible": blueprint["world_bible"],
            "continuity_rules": blueprint["continuity_rules"],
            "scenes": scenes,
        }

    def _build_blueprint(
        self,
        request: dict[str, Any],
        scene_count: int,
        remembered: Any,
        notes: Any,
        repair_findings: str,
    ) -> dict[str, Any]:
        system = (
            "You are POLO AI's Story Director. Create a compact production bible and chronological "
            "scene outline for a video story. Return ONE valid JSON object only, without markdown. "
            "Do not write full scene prompts at this stage. Keep output compact."
        )
        user_data = {
            "task": "Create the shared story bible and exactly the requested number of short scene outlines.",
            "story": str(request.get("prompt", ""))[:12000],
            "scene_count": scene_count,
            "seconds_per_scene": request.get("seconds_per_scene", 8),
            "visual_style": request.get("visual_style", "Roblox-inspired 3D animation"),
            "aspect_ratio": request.get("aspect_ratio", "9:16"),
            "remembered_character_canon": remembered if isinstance(remembered, list) else [],
            "project_memory_notes": notes[-12:] if isinstance(notes, list) else [],
            "review_findings_to_fix": repair_findings,
            "rules": [
                "Keep the user's premise and intended ending; do not add unrelated plot events.",
                "Reuse remembered character IDs, appearance and outfits exactly.",
                "Create no more than 8 characters for compatibility with StoryForge.",
                "Give each scene outline one distinct chronological event and a concrete location.",
                "Use stable character IDs containing only letters, numbers, underscores or hyphens.",
                "Keep the world palette, lighting, atmosphere and recurring elements consistent.",
                "The scene_outlines array must contain exactly the requested number of items.",
            ],
            "required_json_shape": {
                "title": "string",
                "logline": "string",
                "story_summary": "short faithful summary of the complete story",
                "visual_style": "string",
                "aspect_ratio": "9:16, 16:9 or 1:1",
                "characters": [{
                    "id": "stable_id", "name": "string", "appearance": "string",
                    "outfit": "string", "voice": "string", "personality": "string"
                }],
                "world_bible": {
                    "setting": "string", "visual_palette": "string", "lighting": "string",
                    "atmosphere": "string", "recurring_elements": ["string"]
                },
                "continuity_rules": ["string"],
                "scene_outlines": [{
                    "scene_number": 1, "title": "string", "location": "string",
                    "beat": "one concise visible event", "character_ids": ["stable_id"]
                }],
            },
        }
        prompt = json.dumps(user_data, ensure_ascii=False)
        for attempt in range(2):
            result = self._ask_json(system, prompt, self.blueprint_tokens)
            outlines = result.get("scene_outlines")
            if isinstance(outlines, list) and len(outlines) == scene_count:
                result["scene_outlines"] = outlines
                result["characters"] = result.get("characters") if isinstance(result.get("characters"), list) else []
                result["characters"] = result["characters"][:8]
                result["continuity_rules"] = result.get("continuity_rules") if isinstance(result.get("continuity_rules"), list) else []
                result["world_bible"] = result.get("world_bible") if isinstance(result.get("world_bible"), dict) else {}
                result["title"] = self._text(result.get("title"), "Untitled Story", 120)
                result["logline"] = self._text(result.get("logline"), "An animated story.", 500)
                result["story_summary"] = self._text(result.get("story_summary"), request.get("prompt", ""), 1800)
                return result
            prompt = (
                json.dumps(user_data, ensure_ascii=False)
                + f"\nVALIDATION ERROR: return exactly {scene_count} scene_outlines. "
                  "Return the full compact JSON object again; no extra text."
            )
        raise LocalModelError(f"KIRA did not return exactly {scene_count} scene outlines.")

    def _build_scene(
        self,
        request: dict[str, Any],
        blueprint: dict[str, Any],
        outline: dict[str, Any],
        index: int,
        previous: dict[str, Any] | None,
        next_outline: dict[str, Any] | None,
        repair_findings: str,
    ) -> dict[str, Any]:
        number = index + 1
        character_ids = [
            self._text(item, "", 64)
            for item in outline.get("character_ids", [])
            if isinstance(item, str)
        ] if isinstance(outline.get("character_ids"), list) else []
        known_ids = {item.get("id") for item in blueprint["characters"] if isinstance(item, dict)}
        character_ids = [item for item in character_ids if item in known_ids]
        if not character_ids and known_ids:
            character_ids = list(known_ids)[:4]

        system = (
            f"You are POLO AI Scene Planner for scene {number}. Return ONE compact, valid JSON object only. "
            "Plan only this scene. Preserve the shared bible, character IDs, story order and duration. "
            "Do not restate the whole story or generate other scenes."
        )
        payload = {
            "scene_number": number,
            "duration_seconds": int(request.get("seconds_per_scene", 8)),
            "story_summary": blueprint["story_summary"],
            "shared_world_bible": blueprint["world_bible"],
            "visual_style": request.get("visual_style", blueprint.get("visual_style", "Roblox-inspired 3D animation")),
            "aspect_ratio": request.get("aspect_ratio", blueprint.get("aspect_ratio", "9:16")),
            "characters": blueprint["characters"],
            "continuity_rules": blueprint["continuity_rules"],
            "assigned_outline": outline,
            "previous_scene_summary": {
                "location": previous.get("location"),
                "action": previous.get("action"),
                "key_props": previous.get("key_props", []),
                "transition": previous.get("transition", ""),
            } if previous else None,
            "next_scene_outline": next_outline,
            "required_character_ids": character_ids,
            "review_findings_to_fix": repair_findings,
            "output_limits": {
                "action": "one or two concise sentences",
                "visual_prompt": "specific, about 60-100 words",
                "environment_details": "one concise sentence",
                "key_props": "only important visible objects, maximum 8",
            },
            "required_json_shape": {
                "scene_number": number,
                "duration_seconds": int(request.get("seconds_per_scene", 8)),
                "location": "string",
                "action": "visible physical action and reaction",
                "camera_movement": "string",
                "visual_prompt": "action-driven visual instructions",
                "character_ids": character_ids,
                "transition": "string",
                "continuity_notes": "string",
                "environment_details": "string",
                "key_props": ["string"],
                "lighting": "string",
            },
        }
        prompt = json.dumps(payload, ensure_ascii=False)
        result = self._ask_json(system, prompt, self.scene_tokens)
        result["scene_number"] = number
        result["duration_seconds"] = int(request.get("seconds_per_scene", 8))
        result["location"] = self._text(result.get("location"), outline.get("location", "Established story location"), 300)
        result["action"] = self._text(result.get("action"), outline.get("beat", ""), 1200)
        result["camera_movement"] = self._text(result.get("camera_movement"), "Smooth tracking shot following the main action", 300)
        result["visual_prompt"] = self._text(result.get("visual_prompt"), result["action"], 2400)
        raw_ids = result.get("character_ids")
        ids = raw_ids if isinstance(raw_ids, list) else character_ids
        result["character_ids"] = [self._text(item, "", 64) for item in ids if isinstance(item, str) and item in known_ids]
        result["transition"] = self._text(result.get("transition"), "Continue naturally into the next scene", 300)
        result["continuity_notes"] = self._text(result.get("continuity_notes"), "Preserve character identity, wardrobe and world design.", 700)
        result["environment_details"] = self._text(result.get("environment_details"), result["location"], 800)
        props = result.get("key_props")
        result["key_props"] = [self._text(item, "", 100) for item in props[:8] if isinstance(item, str)] if isinstance(props, list) else []
        result["lighting"] = self._text(result.get("lighting"), "Maintain the shared world lighting and palette.", 300)
        if len(result["action"]) < 8 or len(result["visual_prompt"]) < 12:
            raise LocalModelError(f"KIRA returned incomplete details for scene {number}.")
        return result

    def _ask_json(self, system: str, prompt: str, max_tokens: int) -> dict[str, Any]:
        last_error = "invalid JSON"
        for attempt in range(2):
            retry_note = ""
            if attempt:
                retry_note = (
                    "\n\nRETRY: The prior answer was invalid or truncated. Return a smaller complete JSON object. "
                    "Use short strings, include every required key, and do not include markdown or commentary."
                )
            try:
                completion = self.client.complete(
                    system, prompt + retry_note, max_tokens=max_tokens, temperature=0.2
                )
                content = completion.get("content", "") if isinstance(completion, dict) else ""
                finish_reason = completion.get("finish_reason") if isinstance(completion, dict) else None
                if finish_reason == "length":
                    last_error = "provider truncated the response at its output-token limit"
                    continue
                parsed = self._parse_json(content)
                if not isinstance(parsed, dict):
                    raise ValueError("JSON root must be an object")
                return parsed
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                last_error = str(exc)[:220]
        raise LocalModelError(f"KIRA could not produce a complete JSON segment: {last_error}")

    @staticmethod
    def _parse_json(content: Any) -> Any:
        if not isinstance(content, str):
            raise ValueError("model response was not text")
        text = content.strip()
        text = re.sub(r"^\x60{3}(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*\x60{3}$", "", text)
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            start, end = text.find("{"), text.rfind("}")
            if start >= 0 and end > start:
                return json.loads(text[start:end + 1])
            raise

    @staticmethod
    def _text(value: Any, fallback: str, limit: int) -> str:
        if not isinstance(value, str) or not value.strip():
            value = fallback
        return str(value).strip()[:limit]

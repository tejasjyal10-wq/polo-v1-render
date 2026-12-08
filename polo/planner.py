"""Deep-Brain-first planning with deterministic checking and one repair pass."""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from .ai.plan_schema import STORY_PLAN_JSON_SCHEMA
from .ai.review import ReviewCouncil, reports_pass
from .memory import ContinuityConflict, MemoryStore
from .ollama_client import LocalModelError
from .story_state import build_story_state
from .agents import run_agent_contracts
from .schemas import CharacterCard, PlanRequest, StoryPlan


SYSTEM_PROMPT = """You are POLO's Deep Brain, a story director for multi-scene animated videos.
Return only a valid StoryPlan JSON object matching the supplied schema.
Plan every scene as a visually active beat with a clear action and camera movement.
Respect the exact requested scene count and exact seconds per scene.
Use stable character IDs. Keep each character's canonical appearance, outfit, voice and personality unchanged.
Do not invent per-scene wardrobe or appearance changes. Location changes are allowed only when the story calls for them.
Create a shared world_bible (setting, palette, lighting, atmosphere and recurring elements) and use it in every scene.
Give every scene concrete environment_details and lighting. Track important props and their positions when relevant.
Every scene must advance the story with a visible action, reaction or consequence. Avoid static posing and repeated beats.
Keep the story coherent from opening to ending. Use the requested animation style and aspect ratio.
"""


@dataclass
class PlanningResult:
    plan: dict[str, Any]
    planner_mode: str
    repair_attempts: int
    fallback_used: bool
    reviewers: list[dict[str, Any]]
    warnings: list[str]
    planner_provider: str = "unknown"


class PlanningFailure(RuntimeError):
    pass


class PoloPlanner:
    def __init__(self, memory: MemoryStore, model_client: Any | None = None, deep_brain_enabled: bool = True):
        self.memory = memory
        self.model_client = model_client
        self.deep_brain_enabled = deep_brain_enabled
        self.council = ReviewCouncil()

    def plan(self, request: PlanRequest | dict[str, Any]) -> PlanningResult:
        req = request if isinstance(request, PlanRequest) else PlanRequest.model_validate(request)
        context = self.memory.get_context(req.project_id)
        warnings: list[str] = []
        repair_attempts = 0
        mode = "deep_brain"
        fallback_used = False
        plan: StoryPlan | None = None
        validation_issue = ""

        if self.deep_brain_enabled and self.model_client is not None:
            try:
                raw = self.model_client.chat_json(
                    SYSTEM_PROMPT,
                    self._compose_prompt(req, context),
                    STORY_PLAN_JSON_SCHEMA,
                )
                # The repair pass handles both schema errors and reviewer findings.
                try:
                    plan = StoryPlan.model_validate(raw)
                    plan = self._apply_character_memory(plan, context["characters"])
                    reports = self.council.review(plan, req)
                    if not reports_pass(reports):
                        validation_issue = self._format_findings(reports)
                except ValidationError as schema_error:
                    validation_issue = str(schema_error)
                    plan = None
                    reports = []
                if validation_issue:
                    repair_attempts = 1
                    repaired = self.model_client.chat_json(
                        SYSTEM_PROMPT,
                        self._compose_prompt(req, context, previous=raw, errors=validation_issue),
                        STORY_PLAN_JSON_SCHEMA,
                    )
                    plan = self._apply_character_memory(StoryPlan.model_validate(repaired), context["characters"])
                    reports = self.council.review(plan, req)
                    if not reports_pass(reports):
                        validation_issue = self._format_findings(reports)
                        raise PlanningFailure("The repaired plan did not pass review: " + validation_issue)
            except (LocalModelError, ValidationError, PlanningFailure, ValueError, TypeError) as exc:
                warnings.append(f"Deep Brain needed recovery: {str(exc)[:500]}")
                plan = None
        else:
            warnings.append("Deep Brain is unavailable or disabled; used the deterministic Quick Brain fallback.")

        if plan is None:
            mode = "quick_brain_fallback"
            fallback_used = True
            plan = self._quick_plan(req, context["characters"])
            reports = self.council.review(plan, req)
            if not reports_pass(reports):
                raise PlanningFailure("Quick Brain fallback failed validation: " + self._format_findings(reports))

        # Persist only after every reviewer accepts the plan.
        for character in plan.characters:
            known = {item["id"] for item in context["characters"]}
            if character.id not in known:
                try:
                    self.memory.save_character(req.project_id, character)
                except ContinuityConflict as exc:
                    warnings.append(str(exc))
        result = PlanningResult(
            plan=plan.model_dump(),
            planner_mode=mode,
            repair_attempts=repair_attempts,
            fallback_used=fallback_used,
            reviewers=[report.as_dict() for report in reports],
            warnings=warnings,
            planner_provider=(
                str(getattr(self.model_client, "provider_name", "ollama"))
                if not fallback_used else "quick_fallback"
            ),
        )
        self.memory.save_plan(req.project_id, {**result.plan, "_polo": {
            "planner_mode": result.planner_mode,
            "planner_provider": result.planner_provider,
            "repair_attempts": result.repair_attempts,
            "fallback_used": result.fallback_used,
        }})
        self.memory.save_story_state(req.project_id, build_story_state(result.plan))
        agent_report = run_agent_contracts(result.plan, req.prompt)
        for item in agent_report["agents"]:
            warnings.extend(item.get("warnings", []))
        result.warnings[:] = warnings
        return result

    def _compose_prompt(
        self, req: PlanRequest, context: dict[str, Any], previous: dict[str, Any] | None = None, errors: str = ""
    ) -> str:
        payload = {
            "request": req.model_dump(),
            "remembered_character_canon": context["characters"],
            "project_memory_notes": context["notes"][-20:],
            "required_continuity_rules": [
                "Never alter a remembered character's appearance or outfit unless the user explicitly asks.",
                "Keep character IDs stable in every scene.",
                "Define one world bible and preserve its setting, palette, lighting language and recurring elements.",
                "Every scene must contain visible action, camera movement, environment details and lighting.",
                "Track important props across scenes; do not make them appear, disappear or change without a story reason.",
                "Do not add an existing character under a new ID.",
            ],
        }
        if previous is not None:
            payload["previous_invalid_plan"] = previous
            payload["review_findings_to_fix"] = errors
            payload["repair_instruction"] = "Repair the plan while preserving all valid story details."
        return json.dumps(payload, ensure_ascii=False, indent=2)

    @staticmethod
    def _format_findings(reports: list[Any]) -> str:
        return "\n".join(
            f"{report.role}: {finding}" for report in reports for finding in report.findings
        )

    @staticmethod
    def _apply_character_memory(plan: StoryPlan, remembered: list[dict[str, Any]]) -> StoryPlan:
        canonical = {item["id"]: CharacterCard.model_validate(item) for item in remembered}
        result_chars: dict[str, CharacterCard] = {}
        for card in plan.characters:
            result_chars[card.id] = canonical.get(card.id, card)
        for scene in plan.scenes:
            for char_id in scene.character_ids:
                if char_id in canonical:
                    result_chars[char_id] = canonical[char_id]
        return plan.model_copy(update={"characters": list(result_chars.values())})

    @staticmethod
    def _quick_plan(req: PlanRequest, remembered: list[dict[str, Any]]) -> StoryPlan:
        words = req.prompt.strip().split()
        title = " ".join(words[:8]).strip(" .,!?:;") or "Untitled Story"
        title = title[:116]
        beats = [
            ("Opening", "Establish the setting and introduce the central goal through visible movement."),
            ("First obstacle", "An obstacle appears and forces the main character to change direction or strategy."),
            ("Escalation", "The challenge becomes more difficult as the characters work together and move through the environment."),
            ("Turning point", "A clear discovery or decision changes the situation and points toward a solution."),
            ("Resolution", "Show the result through a decisive action and a clear final image."),
        ]
        chars = [CharacterCard.model_validate(item) for item in remembered]
        selected_ids = [card.id for card in chars[:4]]
        scenes: list[dict[str, Any]] = []
        for index in range(req.scene_count):
            label, beat = beats[min(index, len(beats) - 1)]
            if index >= len(beats):
                label = f"Continuation {index + 1}"
                beat = "Continue the consequence of the previous scene with a new physical action that advances the story."
            action = f"{beat} Story premise: {req.prompt[:420]}"
            scene_chars = selected_ids if index < 4 else selected_ids[:2]
            scenes.append({
                "scene_number": index + 1,
                "duration_seconds": req.seconds_per_scene,
                "location": "A coherent animated environment established by the story prompt",
                "action": action[:1190],
                "camera_movement": [
                    "Wide establishing shot with a smooth forward tracking move",
                    "Low-angle follow shot tracking the obstacle and character movement",
                    "Dynamic side-tracking shot with clear foreground and background motion",
                    "Controlled push-in as the turning point is revealed",
                    "Wide pull-back revealing the completed outcome",
                ][index % 5],
                "visual_prompt": (
                    f"{req.visual_style}. {label}: {action[:900]} Keep character designs and clothing locked to the character library. "
                    "Show clear body movement, environmental motion, readable depth and one continuous cinematic action."
                )[:2390],
                "character_ids": scene_chars,
                "transition": "Continue the action naturally into the next scene.",
                "continuity_notes": "Preserve all established character designs, clothing, proportions and world details.",
            })
        return StoryPlan(
            title=title,
            logline=f"An animated story about {req.prompt[:430]}",
            visual_style=req.visual_style,
            aspect_ratio=req.aspect_ratio,
            characters=chars,
            world_bible={
                "setting": f"One coherent animated world derived from this story premise: {req.prompt[:500]}",
                "visual_palette": f"A unified color palette suited to {req.visual_style}; maintain it across all locations.",
                "lighting": "Use consistent cinematic lighting logic; preserve time-of-day and light direction unless the story changes them.",
                "atmosphere": "A cohesive animated atmosphere with readable depth and stable environmental design.",
                "recurring_elements": [],
            },
            continuity_rules=[
                "Character appearance, proportions and outfit are locked across every scene.",
                "Use the same character IDs and established world details throughout.",
                "Keep palette, lighting logic, recurring props and environment design consistent.",
                "Only change a character, prop or location when the story prompt explicitly requires it.",
            ],
            scenes=[
                {**scene,
                 "environment_details": f"Consistent world design for {scene['location']}; preserve established architecture, materials and spatial layout.",
                 "lighting": "Maintain the shared world lighting and color palette."}
                for scene in scenes
            ],
        )

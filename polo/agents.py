"""Validated POLO specialist-agent contracts and deterministic orchestration.

These are software-level agent contracts, not claims of separately trained models.
A configured language model may be used by the planner; deterministic agents never
invent model capabilities.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable


@dataclass(frozen=True)
class AgentResult:
    agent: str
    status: str
    data: dict[str, Any]
    warnings: list[str]


class AgentContractError(ValueError):
    pass


class SpecialistAgent:
    name = "specialist"
    required_keys: tuple[str, ...] = ()

    def validate(self, context: dict[str, Any]) -> None:
        missing = [key for key in self.required_keys if key not in context]
        if missing:
            raise AgentContractError(f"{self.name} missing required context: {', '.join(missing)}")

    def run(self, context: dict[str, Any]) -> AgentResult:
        self.validate(context)
        return AgentResult(self.name, "completed", {}, [])


class StoryUnderstandingAgent(SpecialistAgent):
    name = "story_understanding"
    required_keys = ("prompt",)

    def run(self, context):
        super().validate(context)
        prompt = str(context["prompt"]).strip()
        return AgentResult(self.name, "completed", {
            "prompt": prompt,
            "word_count": len(prompt.split()),
            "instruction": "Preserve the user's intent; do not invent mandatory story facts.",
        }, [])


class StoryDirectorAgent(SpecialistAgent):
    name = "story_director"
    required_keys = ("plan",)

    def run(self, context):
        self.validate(context)
        plan = context["plan"]
        return AgentResult(self.name, "completed", {
            "scene_count": len(plan.get("scenes", [])),
            "title": plan.get("title", ""),
        }, [])


class StoryWriterAgent(SpecialistAgent):
    name = "story_writer"
    required_keys = ("plan",)

    def run(self, context):
        self.validate(context)
        return AgentResult(self.name, "completed", {"role": "narrative refinement"}, [])


class CharacterIntelligenceAgent(SpecialistAgent):
    name = "character_intelligence"
    required_keys = ("plan", "characters")

    def run(self, context):
        self.validate(context)
        ids = {c.get("id") for c in context["characters"]}
        referenced = {cid for s in context["plan"].get("scenes", []) for cid in s.get("character_ids", [])}
        missing = sorted(str(cid) for cid in referenced - ids)
        return AgentResult(self.name, "completed", {"character_ids": sorted(x for x in ids if x)},
                           [f"Unknown character reference: {x}" for x in missing])


class WorldBuilderAgent(SpecialistAgent):
    name = "world_builder"
    required_keys = ("world_bible",)


class ScenePlannerAgent(SpecialistAgent):
    name = "scene_planner"
    required_keys = ("plan",)


class MotionActionPlannerAgent(SpecialistAgent):
    name = "motion_action_planner"
    required_keys = ("plan",)

    def run(self, context):
        self.validate(context)
        warnings = []
        for scene in context["plan"].get("scenes", []):
            action = str(scene.get("action", ""))
            if len(action.split()) < 4:
                warnings.append(f"Scene {scene.get('scene_number')} action may be too vague.")
        return AgentResult(self.name, "completed", {"motion_planned_scenes": len(context["plan"].get("scenes", []))}, warnings)


class CameraDirectorAgent(SpecialistAgent):
    name = "camera_director"
    required_keys = ("plan",)


class VisualContinuityAgent(SpecialistAgent):
    name = "visual_continuity"
    required_keys = ("plan",)

    def run(self, context):
        self.validate(context)
        scenes = context["plan"].get("scenes", [])
        warnings = []
        for i in range(1, len(scenes)):
            if scenes[i].get("location") == scenes[i-1].get("location") and scenes[i].get("transition") == "":
                warnings.append(f"Scene {scenes[i].get('scene_number')} continues the same location without an explicit transition.")
        return AgentResult(self.name, "completed", {"checked_scenes": len(scenes)}, warnings)


class ReviewCouncilAgent(SpecialistAgent):
    name = "review_council"
    required_keys = ("plan",)


class VideoGenerationDirectorAgent(SpecialistAgent):
    name = "video_generation_director"
    required_keys = ("plan",)


class AudioDirectorAgent(SpecialistAgent):
    name = "audio_director"
    required_keys = ("plan",)


AGENT_CLASSES = (
    StoryUnderstandingAgent, StoryDirectorAgent, StoryWriterAgent,
    CharacterIntelligenceAgent, WorldBuilderAgent, ScenePlannerAgent,
    MotionActionPlannerAgent, CameraDirectorAgent, VisualContinuityAgent,
    ReviewCouncilAgent, VideoGenerationDirectorAgent, AudioDirectorAgent,
)


def run_agent_contracts(plan: dict[str, Any], prompt: str = "") -> dict[str, Any]:
    """Run all specialist contracts without pretending they are independent models."""
    context = {
        "prompt": prompt,
        "plan": plan,
        "characters": plan.get("characters", []),
        "world_bible": plan.get("world_bible", {}),
    }
    results = []
    for cls in AGENT_CLASSES:
        result = cls().run(context)
        results.append({"agent": result.agent, "status": result.status, "data": result.data, "warnings": result.warnings})
    return {"agents": results, "completed": all(item["status"] == "completed" for item in results)}

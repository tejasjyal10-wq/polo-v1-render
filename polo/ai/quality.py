"""Deterministic scene-quality checks for story plans.

These checks are deliberately conservative: they flag duplicated scene beats and
missing progression signals without claiming to judge rendered visual quality.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from ..schemas import StoryPlan


@dataclass(frozen=True)
class SceneQualityFinding:
    code: str
    scene_numbers: tuple[int, ...]
    message: str

    def as_dict(self) -> dict:
        return {
            "code": self.code,
            "scene_numbers": list(self.scene_numbers),
            "message": self.message,
        }


def _tokens(value: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", value.lower()))


def _similarity(left: str, right: str) -> float:
    a, b = _tokens(left), _tokens(right)
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


class SceneQualityAuditor:
    """Find repeated beats and underspecified scene actions before rendering."""

    def __init__(self, action_similarity_threshold: float = 0.88):
        if not 0.5 <= action_similarity_threshold <= 1.0:
            raise ValueError("action_similarity_threshold must be between 0.5 and 1.0")
        self.action_similarity_threshold = action_similarity_threshold

    def audit(self, plan: StoryPlan) -> list[SceneQualityFinding]:
        findings: list[SceneQualityFinding] = []
        scenes = plan.scenes

        for scene in scenes:
            words = _tokens(scene.action)
            if len(words) < 5:
                findings.append(SceneQualityFinding(
                    "ACTION_TOO_VAGUE", (scene.scene_number,),
                    f"Scene {scene.scene_number} action needs more concrete detail to communicate a visible beat.",
                ))

        for index, current in enumerate(scenes):
            for previous in scenes[:index]:
                if _similarity(previous.action, current.action) >= self.action_similarity_threshold:
                    findings.append(SceneQualityFinding(
                        "REPEATED_ACTION_BEAT",
                        (previous.scene_number, current.scene_number),
                        f"Scenes {previous.scene_number} and {current.scene_number} have near-duplicate action descriptions; give the later scene a distinct development or consequence.",
                    ))
                    break
                if _similarity(previous.visual_prompt, current.visual_prompt) >= 0.96:
                    findings.append(SceneQualityFinding(
                        "REPEATED_VISUAL_PROMPT",
                        (previous.scene_number, current.scene_number),
                        f"Scenes {previous.scene_number} and {current.scene_number} have nearly identical visual prompts.",
                    ))
                    break

        return findings

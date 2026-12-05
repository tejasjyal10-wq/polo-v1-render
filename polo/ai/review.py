"""Collaborative, role-based quality review for generated story plans."""
from __future__ import annotations

from dataclasses import dataclass, asdict
from ..schemas import PlanRequest, StoryPlan
from .quality import SceneQualityAuditor


@dataclass
class ReviewerReport:
    role: str
    passed: bool
    findings: list[str]

    def as_dict(self) -> dict:
        return asdict(self)


class ReviewCouncil:
    """Three independent rule-based reviewers; no extra model call is required."""

    def __init__(self) -> None:
        self.quality_auditor = SceneQualityAuditor()

    def review(self, plan: StoryPlan, request: PlanRequest) -> list[ReviewerReport]:
        story_findings: list[str] = []
        continuity_findings: list[str] = []
        production_findings: list[str] = []

        if len(plan.scenes) != request.scene_count:
            story_findings.append(f"Expected {request.scene_count} scenes, received {len(plan.scenes)}.")
        if not plan.logline.strip():
            story_findings.append("The story needs a clear central premise.")
        expected_numbers = list(range(1, request.scene_count + 1))
        actual_numbers = [scene.scene_number for scene in plan.scenes]
        if actual_numbers != expected_numbers:
            story_findings.append("Scene numbers must be sequential from 1 through the requested scene count.")

        char_ids = [character.id for character in plan.characters]
        if len(char_ids) != len(set(char_ids)):
            continuity_findings.append("Character IDs must be unique.")
        defined = set(char_ids)
        for scene in plan.scenes:
            unknown = sorted(set(scene.character_ids) - defined)
            if unknown:
                continuity_findings.append(
                    f"Scene {scene.scene_number} references unknown character IDs: {', '.join(unknown)}."
                )
            if len(scene.character_ids) != len(set(scene.character_ids)):
                continuity_findings.append(f"Scene {scene.scene_number} repeats a character ID.")
        if not any("appearance" in rule.lower() or "outfit" in rule.lower() for rule in plan.continuity_rules):
            continuity_findings.append("Add an explicit locked appearance-and-outfit continuity rule.")

        world = plan.world_bible
        for field_name in ("setting", "visual_palette", "lighting", "atmosphere"):
            if not getattr(world, field_name).strip():
                continuity_findings.append(f"World Bible needs a shared {field_name.replace('_', ' ')} description.")

        for scene in plan.scenes:
            if scene.duration_seconds != request.seconds_per_scene:
                production_findings.append(
                    f"Scene {scene.scene_number} duration must be {request.seconds_per_scene} seconds."
                )
            if len(scene.visual_prompt.strip()) < 20:
                production_findings.append(f"Scene {scene.scene_number} visual prompt is too brief.")
            if len(scene.action.strip()) < 12:
                production_findings.append(f"Scene {scene.scene_number} needs a clearer visible action.")
            if not scene.camera_movement.strip():
                production_findings.append(f"Scene {scene.scene_number} needs a camera direction.")
            if len(scene.environment_details.strip()) < 12:
                production_findings.append(f"Scene {scene.scene_number} needs concrete environment details for visual continuity.")
            if len(scene.lighting.strip()) < 8:
                production_findings.append(f"Scene {scene.scene_number} needs a lighting direction.")
            if len(scene.key_props) != len(set(scene.key_props)):
                continuity_findings.append(f"Scene {scene.scene_number} repeats a key prop entry.")

        quality_findings = [finding.message for finding in self.quality_auditor.audit(plan)]

        reports = [
            ReviewerReport("Story Director", not story_findings, story_findings),
            ReviewerReport("Continuity Guardian", not continuity_findings, continuity_findings),
            ReviewerReport("Production Editor", not production_findings, production_findings),
            ReviewerReport("Scene Quality Auditor", not quality_findings, quality_findings),
        ]
        return reports


def reports_pass(reports: list[ReviewerReport]) -> bool:
    return all(report.passed for report in reports)

from polo.ai.review import ReviewCouncil, reports_pass
from polo.schemas import PlanRequest, StoryPlan
from .helpers import valid_plan, sample_character


def test_council_accepts_valid_plan():
    request = PlanRequest(project_id="p1", prompt="Aarav explores a mysterious city.", scene_count=3, seconds_per_scene=8)
    plan = StoryPlan.model_validate(valid_plan(request, [sample_character()]))
    reports = ReviewCouncil().review(plan, request)
    assert reports_pass(reports)
    assert {r.role for r in reports} == {"Story Director", "Continuity Guardian", "Production Editor", "Scene Quality Auditor"}


def test_council_flags_wrong_duration():
    request = PlanRequest(project_id="p1", prompt="Aarav explores a mysterious city.", scene_count=2, seconds_per_scene=8)
    raw = valid_plan(request)
    raw["scenes"][0]["duration_seconds"] = 3
    reports = ReviewCouncil().review(StoryPlan.model_validate(raw), request)
    assert not reports_pass(reports)
    assert any("duration" in finding for report in reports for finding in report.findings)


def test_council_rejects_plan_without_world_bible_and_scene_environment():
    request = PlanRequest(project_id="p1", prompt="Aarav explores a mysterious city.", scene_count=1, seconds_per_scene=8)
    raw = valid_plan(request)
    raw["world_bible"]["lighting"] = ""
    raw["scenes"][0]["environment_details"] = ""
    reports = ReviewCouncil().review(StoryPlan.model_validate(raw), request)
    findings = [finding for report in reports for finding in report.findings]
    assert any("World Bible" in finding and "lighting" in finding for finding in findings)
    assert any("environment details" in finding for finding in findings)


def test_quality_auditor_flags_repeated_scene_actions():
    request = PlanRequest(project_id="p1", prompt="Aarav explores a mysterious city.", scene_count=2, seconds_per_scene=8)
    raw = valid_plan(request)
    raw["scenes"][1]["action"] = raw["scenes"][0]["action"]
    reports = ReviewCouncil().review(StoryPlan.model_validate(raw), request)
    quality = next(report for report in reports if report.role == "Scene Quality Auditor")
    assert not quality.passed
    assert any("near-duplicate action" in finding for finding in quality.findings)


def test_quality_auditor_accepts_distinct_scene_actions():
    request = PlanRequest(project_id="p1", prompt="Aarav explores a mysterious city.", scene_count=2, seconds_per_scene=8)
    raw = valid_plan(request)
    raw["scenes"][0]["action"] = "Aarav unlocks the ancient gate using the glowing key."
    raw["scenes"][1]["action"] = "Mira crosses the bridge and activates the distant beacon."
    reports = ReviewCouncil().review(StoryPlan.model_validate(raw), request)
    quality = next(report for report in reports if report.role == "Scene Quality Auditor")
    assert quality.passed

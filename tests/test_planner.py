from polo.planner import PoloPlanner
from polo.schemas import PlanRequest
from .helpers import valid_plan, sample_character


class FakeModel:
    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.calls = 0

    def chat_json(self, *_args):
        self.calls += 1
        item = self.outputs.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def test_deep_brain_is_primary_and_plan_is_saved(memory):
    request = PlanRequest(project_id="story-1", prompt="Aarav saves a floating city.", scene_count=2, seconds_per_scene=8)
    model = FakeModel([valid_plan(request, [sample_character()])])
    result = PoloPlanner(memory, model).plan(request)
    assert result.planner_mode == "deep_brain"
    assert result.fallback_used is False
    assert len(result.plan["scenes"]) == 2
    assert model.calls == 1
    assert memory.list_characters("story-1")[0].id == "aarav"


def test_deep_brain_invalid_duration_gets_one_repair(memory):
    request = PlanRequest(project_id="story-2", prompt="Aarav explores a space station.", scene_count=2, seconds_per_scene=8)
    invalid = valid_plan(request, [sample_character()])
    invalid["scenes"][0]["duration_seconds"] = 4
    fixed = valid_plan(request, [sample_character()])
    model = FakeModel([invalid, fixed])
    result = PoloPlanner(memory, model).plan(request)
    assert result.repair_attempts == 1
    assert result.planner_mode == "deep_brain"
    assert model.calls == 2
    assert result.plan["scenes"][0]["duration_seconds"] == 8


def test_unavailable_model_uses_explicit_quick_brain_fallback(memory):
    request = PlanRequest(project_id="story-3", prompt="Aarav finds a hidden underground city.", scene_count=4, seconds_per_scene=6)
    result = PoloPlanner(memory, model_client=None).plan(request)
    assert result.planner_mode == "quick_brain_fallback"
    assert result.fallback_used is True
    assert len(result.plan["scenes"]) == 4
    assert all(scene["duration_seconds"] == 6 for scene in result.plan["scenes"])
    assert result.plan["world_bible"]["setting"]
    assert all(scene["environment_details"] for scene in result.plan["scenes"])
    assert all(scene["lighting"] for scene in result.plan["scenes"])
    assert all(report["passed"] for report in result.reviewers)


def test_schema_failure_gets_repair_before_fallback(memory):
    request = PlanRequest(project_id="story-4", prompt="Aarav uncovers a moon temple.", scene_count=2, seconds_per_scene=8)
    fixed = valid_plan(request, [sample_character()])
    model = FakeModel([{"title": "broken schema"}, fixed])
    result = PoloPlanner(memory, model).plan(request)
    assert result.planner_mode == "deep_brain"
    assert result.repair_attempts == 1
    assert result.fallback_used is False
    assert model.calls == 2

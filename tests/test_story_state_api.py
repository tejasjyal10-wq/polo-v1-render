from fastapi.testclient import TestClient
from polo.api import create_app
from polo.memory import MemoryStore
from polo.planner import PoloPlanner
from tests.test_api import FakeModel
from tests.helpers import valid_plan, sample_character


def test_story_state_and_context_api(tmp_path):
    db = str(tmp_path / "state.sqlite3")
    memory = MemoryStore(db)
    from polo.schemas import PlanRequest
    request = PlanRequest(project_id="state-project", prompt="Aarav explores an ancient island.", scene_count=2, seconds_per_scene=8)
    client = TestClient(create_app(db, PoloPlanner(memory, FakeModel(request))))
    assert client.post("/api/v1/plan", json=request.model_dump()).status_code == 200
    state = client.get("/api/v1/projects/state-project/story-state")
    assert state.status_code == 200
    assert state.json()["story_state"]["current_scene"] == 2
    context = client.get("/api/v1/projects/state-project/context?q=island")
    assert context.status_code == 200

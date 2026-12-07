from fastapi.testclient import TestClient
from polo.api import create_app
from polo.memory import MemoryStore
from polo.planner import PoloPlanner
from .helpers import valid_plan, sample_character


class FakeModel:
    def __init__(self, request):
        self.request = request
    def chat_json(self, *_args):
        return valid_plan(self.request, [sample_character()])


def test_api_plan_and_character_lock(tmp_path):
    from polo.schemas import PlanRequest
    request = PlanRequest(project_id="api-project", prompt="Aarav explores an ancient island.", scene_count=2, seconds_per_scene=8)
    memory = MemoryStore(str(tmp_path / "api.sqlite3"))
    planner = PoloPlanner(memory, FakeModel(request))
    client = TestClient(create_app(str(tmp_path / "api.sqlite3"), planner))
    response = client.post("/api/v1/plan", json=request.model_dump())
    assert response.status_code == 200
    assert response.json()["polo"]["planner_mode"] == "deep_brain"
    character = client.get("/api/v1/projects/api-project/characters").json()["characters"][0]
    assert character["id"] == "aarav"
    changed = {**character, "outfit": "Different costume"}
    conflict = client.post("/api/v1/projects/api-project/characters", json={"character": changed})
    assert conflict.status_code == 409


def test_queued_plan_job_api(tmp_path):
    db = str(tmp_path / "queue.sqlite3")
    client = TestClient(create_app(db, PoloPlanner(MemoryStore(db), None)))
    payload = {
        "project_id": "queued-project",
        "prompt": "A robot discovers a garden.",
        "scene_count": 3,
        "seconds_per_scene": 8,
        "visual_style": "Roblox-inspired animation",
        "aspect_ratio": "9:16",
    }
    response = client.post("/api/v1/jobs/plan", json=payload)
    assert response.status_code == 202
    job_id = response.json()["job_id"]
    assert client.get(f"/api/v1/jobs/{job_id}").json()["job"]["status"] == "queued"


def test_render_scene_job_is_persisted(tmp_path):
    db = str(tmp_path / "video-api.sqlite3")
    client = TestClient(create_app(db, PoloPlanner(MemoryStore(db), None)))
    response = client.post("/api/v1/jobs/render-scene", json={
        "project_id": "video-project",
        "prompt": "A Roblox-style hero leaps over a glowing bridge.",
        "negative_prompt": "frozen subject, blur",
        "seed": 42,
    })
    assert response.status_code == 202
    job_id = response.json()["job_id"]
    job = client.get(f"/api/v1/jobs/{job_id}").json()["job"]
    assert job["job_type"] == "render_scene"
    assert job["payload"]["seed"] == 42
    assert job["status"] == "queued"


def test_queued_full_story_render_api(tmp_path):
    db = str(tmp_path / "story-render-api.sqlite3")
    client = TestClient(create_app(db, PoloPlanner(MemoryStore(db), None)))
    response = client.post("/api/v1/jobs/render-story", json={
        "project_id": "story-render-project", "prompt": "A small robot finds a hidden garden.",
        "scene_count": 2, "seconds_per_scene": 6, "visual_style": "stylized animation", "aspect_ratio": "9:16"
    })
    assert response.status_code == 202
    job = client.get(f"/api/v1/jobs/{response.json()['job_id']}").json()["job"]
    assert job["job_type"] == "render_story"
    assert job["status"] == "queued"


def test_health_diagnostics_and_missing_job_contract(tmp_path):
    db = str(tmp_path / "diagnostics.sqlite3")
    client = TestClient(create_app(db, PoloPlanner(MemoryStore(db), None)))
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["version"] == "1.0.0"
    diagnostics = client.get("/api/v1/diagnostics")
    assert diagnostics.status_code == 200
    assert diagnostics.json()["worker_required_for_queued_jobs"] is True
    missing = client.get("/api/v1/jobs/not-a-real-job")
    assert missing.status_code == 404


def test_invalid_plan_request_is_rejected(tmp_path):
    db = str(tmp_path / "validation.sqlite3")
    client = TestClient(create_app(db, PoloPlanner(MemoryStore(db), None)))
    response = client.post("/api/v1/jobs/plan", json={
        "project_id": "bad-project",
        "prompt": "too short",
        "scene_count": 500,
    })
    assert response.status_code == 422


def test_health_reports_database_unavailable(tmp_path, monkeypatch):
    import sqlite3

    app = create_app(str(tmp_path / "health.sqlite3"), PoloPlanner(MemoryStore(str(tmp_path / "health.sqlite3")), None))

    def unavailable():
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(app.state.memory, "health_check", unavailable)
    response = TestClient(app).get("/health")
    assert response.status_code == 503
    assert response.json()["ok"] is False
    assert response.json()["database"] == "unavailable"


def test_video_diagnostics_reports_workflow_and_server_status(tmp_path, monkeypatch):
    import polo.api as api_module

    class FakeEngine:
        def __init__(self, *_args, **_kwargs):
            pass

        def diagnostics(self):
            return {"workflow_exists": True, "comfyui_available": True, "workflow_path": "workflow.json"}

    monkeypatch.setattr(api_module, "ComfyUIEngine", FakeEngine)
    db = str(tmp_path / "video-diagnostics.sqlite3")
    client = TestClient(create_app(db, PoloPlanner(MemoryStore(db), None)))
    response = client.get("/api/v1/video/diagnostics")
    assert response.status_code == 200
    assert response.json()["ok"] is True
    assert response.json()["comfyui_available"] is True


def test_api_token_protects_versioned_api_but_not_health(tmp_path):
    db = str(tmp_path / "auth.sqlite3")
    app = create_app(db, PoloPlanner(MemoryStore(db), None))
    app.state.api_token = "test-secret-token"
    client = TestClient(app)

    # Health probes remain available to local process monitors.
    assert client.get("/health").status_code == 200
    # All versioned API routes are denied without a valid bearer token.
    denied = client.get("/api/v1/diagnostics")
    assert denied.status_code == 401
    assert denied.headers["www-authenticate"] == "Bearer"
    assert denied.json()["ok"] is False
    assert client.get("/api/v1/diagnostics", headers={"Authorization": "Bearer wrong"}).status_code == 401

    allowed = client.get("/api/v1/diagnostics", headers={"Authorization": "Bearer test-secret-token"})
    assert allowed.status_code == 200
    assert allowed.json()["api_token_auth_enabled"] is True


def test_api_token_auth_is_disabled_when_unconfigured(tmp_path):
    db = str(tmp_path / "no-auth.sqlite3")
    client = TestClient(create_app(db, PoloPlanner(MemoryStore(db), None)))
    response = client.get("/api/v1/diagnostics")
    assert response.status_code == 200
    assert response.json()["api_token_auth_enabled"] is False


def test_kira_diagnostics_and_chat(monkeypatch, tmp_path):
    import polo.api as api_module

    class FakeKira:
        def __init__(self, *_args, **_kwargs):
            self.configured = True

        def chat(self, message, max_tokens=400):
            assert message == "Classify this short note."
            assert max_tokens == 120
            return "classification: note"

    monkeypatch.setattr(api_module, "KiraClient", FakeKira)
    db = str(tmp_path / "kira.sqlite3")
    client = TestClient(create_app(db, PoloPlanner(MemoryStore(db), None)))
    diagnostics = client.get("/api/v1/kira/diagnostics")
    assert diagnostics.status_code == 200
    assert diagnostics.json()["name"] == "KIRA"
    response = client.post("/api/v1/kira/chat", json={
        "message": "Classify this short note.",
        "max_tokens": 120,
    })
    assert response.status_code == 200
    assert response.json()["name"] == "KIRA"
    assert response.json()["response"] == "classification: note"


def test_kira_chat_reports_unconfigured_provider(monkeypatch, tmp_path):
    import polo.api as api_module
    from polo.kira import KiraError

    class MissingKira:
        def __init__(self, *_args, **_kwargs):
            pass

        def chat(self, *_args, **_kwargs):
            raise KiraError("KIRA is not configured.")

    monkeypatch.setattr(api_module, "KiraClient", MissingKira)
    db = str(tmp_path / "kira-missing.sqlite3")
    client = TestClient(create_app(db, PoloPlanner(MemoryStore(db), None)))
    response = client.post("/api/v1/kira/chat", json={"message": "Hello KIRA"})
    assert response.status_code == 503
    assert "not configured" in response.json()["detail"]

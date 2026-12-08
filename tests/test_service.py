from types import SimpleNamespace

from polo import service
from polo.kira_planner import KiraStoryPlanner


class FakeKira:
    configured = True


def test_kira_is_selected_when_configured_for_planning(monkeypatch):
    monkeypatch.setattr(service, "settings", SimpleNamespace(
        planner_provider="kira", deep_brain_enabled=True, kira_api_key="test-token",
        kira_api_base_url="https://example.invalid/v1", kira_model="test-model",
        kira_timeout_seconds=5, kira_blueprint_tokens=800, kira_scene_tokens=700,
    ))
    monkeypatch.setattr(service, "KiraClient", lambda *_args: FakeKira())

    client = service.build_model_client()

    assert isinstance(client, KiraStoryPlanner)
    assert client.provider_name == "kira_chunked"


def test_kira_provider_does_not_silently_claim_to_be_ready_without_a_key(monkeypatch):
    class MissingKira:
        configured = False

    monkeypatch.setattr(service, "settings", SimpleNamespace(
        planner_provider="kira", deep_brain_enabled=True, kira_api_key="",
        kira_api_base_url="https://example.invalid/v1", kira_model="test-model",
        kira_timeout_seconds=5, kira_blueprint_tokens=800, kira_scene_tokens=700,
    ))
    monkeypatch.setattr(service, "KiraClient", lambda *_args: MissingKira())

    assert service.build_model_client() is None


def test_disabled_deep_brain_uses_explicit_fallback(monkeypatch):
    monkeypatch.setattr(service, "settings", SimpleNamespace(
        planner_provider="kira", deep_brain_enabled=False, kira_api_key="test-token",
        kira_api_base_url="https://example.invalid/v1", kira_model="test-model",
        kira_timeout_seconds=5, kira_blueprint_tokens=800, kira_scene_tokens=700,
    ))
    monkeypatch.setattr(service, "KiraClient", lambda *_args: FakeKira())

    assert service.build_model_client() is None

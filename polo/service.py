"""Application service shared by synchronous API calls and the queue worker."""
from __future__ import annotations

from .config import settings
from .memory import MemoryStore
from .ollama_client import OllamaClient
from .kira import KiraClient
from .kira_planner import KiraStoryPlanner
from .planner import PoloPlanner


def build_model_client():
    """Select a real planner provider without silently calling the Quick Brain AI."""
    provider = settings.planner_provider if settings.planner_provider in {"auto", "kira", "ollama", "quick"} else "auto"
    if not settings.deep_brain_enabled or provider == "quick":
        return None

    kira = KiraClient(
        settings.kira_api_base_url,
        settings.kira_api_key,
        settings.kira_model,
        settings.kira_timeout_seconds,
    )
    if provider == "kira":
        if not kira.configured:
            return None
        return KiraStoryPlanner(
            kira,
            blueprint_tokens=settings.kira_blueprint_tokens,
            scene_tokens=settings.kira_scene_tokens,
        )

    if provider == "auto" and kira.configured:
        return KiraStoryPlanner(
            kira,
            blueprint_tokens=settings.kira_blueprint_tokens,
            scene_tokens=settings.kira_scene_tokens,
        )

    ollama = OllamaClient(settings.ollama_url, settings.ollama_model, settings.ollama_timeout_seconds)
    if provider == "auto":
        # Do not spend the full inference timeout merely to discover that cloud
        # hosting has no Ollama daemon. The real client retains the full timeout.
        probe = OllamaClient(settings.ollama_url, settings.ollama_model, min(settings.ollama_timeout_seconds, 3))
        if not probe.is_available():
            return None
    return ollama


def selected_planner_provider(model_client=None) -> str:
    if model_client is None:
        return "quick_fallback"
    return str(getattr(model_client, "provider_name", "ollama"))


def build_planner(database_path: str | None = None, memory: MemoryStore | None = None) -> PoloPlanner:
    db_path = database_path or settings.database_path
    active_memory = memory or MemoryStore(db_path)
    model = build_model_client()
    return PoloPlanner(active_memory, model, settings.deep_brain_enabled)

"""Application service shared by synchronous API calls and the queue worker."""
from .config import settings
from .memory import MemoryStore
from .ollama_client import OllamaClient
from .planner import PoloPlanner


def build_planner(database_path: str | None = None) -> PoloPlanner:
    db_path = database_path or settings.database_path
    memory = MemoryStore(db_path)
    model = OllamaClient(settings.ollama_url, settings.ollama_model, settings.ollama_timeout_seconds)
    return PoloPlanner(memory, model, settings.deep_brain_enabled)

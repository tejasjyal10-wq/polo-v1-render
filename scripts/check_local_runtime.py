"""Print a clear runtime report without downloading any models."""
from __future__ import annotations
import json
import shutil
from polo.config import settings
from polo.memory import MemoryStore
from polo.ollama_client import OllamaClient, LocalModelError


def main() -> None:
    settings.ensure_directories()
    memory = MemoryStore(settings.database_path)
    database_ready = memory.health_check()
    media_tools = {
        "ffmpeg_available": shutil.which("ffmpeg") is not None,
        "ffprobe_available": shutil.which("ffprobe") is not None,
    }
    client = OllamaClient(settings.ollama_url, settings.ollama_model, 5)
    try:
        installed = client.list_models()
        report = {
            "database_initialized": database_ready,
            **media_tools,
            "ollama_available": True,
            "configured_model": settings.ollama_model,
            "configured_model_installed": settings.ollama_model in installed,
            "installed_models": installed,
        }
    except LocalModelError as exc:
        report = {
            "database_initialized": database_ready,
            **media_tools,
            "ollama_available": False,
            "configured_model": settings.ollama_model,
            "warning": str(exc),
        }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

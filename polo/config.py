"""Environment-backed configuration for POLO AI."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    app_name: str = "POLO AI"
    app_version: str = "1.1.0"
    database_path: str = os.getenv("POLO_DATABASE_PATH", "data/polo.sqlite3")
    api_token: str = os.getenv("POLO_API_TOKEN", "").strip()
    planner_provider: str = os.getenv("POLO_PLANNER_PROVIDER", "auto").strip().lower()
    ollama_url: str = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
    ollama_model: str = os.getenv("POLO_MODEL", "qwen3.5:4b")
    ollama_timeout_seconds: int = int(os.getenv("POLO_MODEL_TIMEOUT", "180"))
    kira_api_base_url: str = os.getenv("KIRA_API_BASE_URL", "https://router.huggingface.co/v1").rstrip("/")
    kira_api_key: str = (os.getenv("KIRA_API_KEY") or os.getenv("HF_TOKEN", "")).strip()
    kira_model: str = os.getenv("KIRA_MODEL", "Qwen/Qwen2.5-1.5B-Instruct")
    kira_timeout_seconds: int = int(os.getenv("KIRA_TIMEOUT_SECONDS", "45"))
    kira_blueprint_tokens: int = min(800, max(256, int(os.getenv("KIRA_PLAN_BLUEPRINT_TOKENS", "800"))))
    kira_scene_tokens: int = min(800, max(256, int(os.getenv("KIRA_PLAN_SCENE_TOKENS", "700"))))
    deep_brain_enabled: bool = _env_bool("POLO_DEEP_BRAIN_ENABLED", True)
    worker_poll_seconds: float = float(os.getenv("POLO_WORKER_POLL_SECONDS", "2"))
    max_job_attempts: int = int(os.getenv("POLO_MAX_JOB_ATTEMPTS", "3"))
    comfyui_url: str = os.getenv("COMFYUI_URL", "http://127.0.0.1:8188")
    comfyui_workflow: str = os.getenv("COMFYUI_WORKFLOW", "workflows/video_api_workflow.json")
    video_output_dir: str = os.getenv("POLO_VIDEO_OUTPUT_DIR", "outputs")
    video_job_timeout_seconds: int = int(os.getenv("POLO_VIDEO_TIMEOUT", "1800"))
    render_retry_attempts: int = int(os.getenv("POLO_RENDER_RETRY_ATTEMPTS", "3"))
    render_retry_base_seconds: float = float(os.getenv("POLO_RENDER_RETRY_BASE_SECONDS", "1"))

    def ensure_directories(self) -> None:
        Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        Path(self.video_output_dir).mkdir(parents=True, exist_ok=True)


settings = Settings()

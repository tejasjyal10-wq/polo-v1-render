"""POLO v0.8 HTTP API with optional shared-token protection."""
from __future__ import annotations

import sqlite3
import hmac
import tempfile
from pathlib import Path

from starlette.middleware.base import BaseHTTPMiddleware

from fastapi import FastAPI, HTTPException, File, UploadFile
from fastapi.responses import JSONResponse

from .config import settings
from .memory import ContinuityConflict, MemoryStore
from .ollama_client import OllamaClient, LocalModelError
from .kira import KiraClient, KiraError
from .planner import PoloPlanner
from .service import build_planner, selected_planner_provider
from .schemas import CharacterCreate, KiraChatRequest, MemoryNoteCreate, PlanRequest, VideoSceneRequest
from .video.comfyui import ComfyUIEngine
from .video.inspector import inspect_video, VideoInspectionError


def create_app(database_path: str | None = None, planner: PoloPlanner | None = None) -> FastAPI:
    db_path = database_path or settings.database_path
    memory = planner.memory if planner is not None else MemoryStore(db_path)
    active_planner = planner
    app = FastAPI(title="POLO AI", version="1.1.0", description="Local-first story intelligence, continuity, project backup/restore and protected API")
    app.state.api_token = settings.api_token

    class ApiTokenMiddleware(BaseHTTPMiddleware):
        async def dispatch(self, request, call_next):
            token = app.state.api_token
            if token and request.url.path.startswith("/api/v1/"):
                authorization = request.headers.get("authorization", "")
                scheme, _, supplied = authorization.partition(" ")
                if scheme.lower() != "bearer" or not supplied or not hmac.compare_digest(supplied, token):
                    return JSONResponse(
                        status_code=401,
                        content={"ok": False, "error": "Authentication required. Provide the configured POLO_API_TOKEN as a Bearer token."},
                        headers={"WWW-Authenticate": "Bearer"},
                    )
            return await call_next(request)

    app.add_middleware(ApiTokenMiddleware)
    app.state.memory = memory
    app.state.planner = active_planner

    def get_planner() -> PoloPlanner:
        if app.state.planner is None:
            app.state.planner = build_planner(db_path, memory=memory)
        return app.state.planner

    @app.get("/health")
    def health() -> dict:
        try:
            database_ready = memory.health_check()
        except sqlite3.Error:
            database_ready = False
        if not database_ready:
            return JSONResponse(
                status_code=503,
                content={"ok": False, "app": "POLO AI", "version": "1.1.0", "database": "unavailable"},
            )
        return {"ok": True, "app": "POLO AI", "version": "1.1.0", "database": "ready"}

    @app.get("/api/v1/diagnostics")
    def diagnostics() -> dict:
        try:
            model = OllamaClient(settings.ollama_url, settings.ollama_model, min(settings.ollama_timeout_seconds, 5))
            models = model.list_models()
            active_planner = get_planner()
            provider = selected_planner_provider(active_planner.model_client)
            return {
                "ok": True,
                "deep_brain_enabled": settings.deep_brain_enabled,
                "configured_planner_provider": settings.planner_provider,
                "selected_planner_provider": provider,
                "planner_ready": active_planner.model_client is not None,
                "ollama_available": True,
                "configured_model": settings.ollama_model,
                "configured_model_installed": settings.ollama_model in models,
                "installed_models": models,
                "kira_configured": bool(settings.kira_api_key),
                "kira_model": settings.kira_model,
                "kira_chunked_planning": True,
                "worker_required_for_queued_jobs": True,
                "api_token_auth_enabled": bool(app.state.api_token),
            }
        except LocalModelError as exc:
            active_planner = get_planner()
            provider = selected_planner_provider(active_planner.model_client)
            return {
                "ok": True,
                "deep_brain_enabled": settings.deep_brain_enabled,
                "configured_planner_provider": settings.planner_provider,
                "selected_planner_provider": provider,
                "planner_ready": active_planner.model_client is not None,
                "ollama_available": False,
                "configured_model": settings.ollama_model,
                "kira_configured": bool(settings.kira_api_key),
                "kira_model": settings.kira_model,
                "kira_chunked_planning": True,
                "warning": str(exc),
                "worker_required_for_queued_jobs": True,
                "api_token_auth_enabled": bool(app.state.api_token),
            }

    @app.get("/api/v1/kira/diagnostics")
    def kira_diagnostics() -> dict:
        client = KiraClient(
            settings.kira_api_base_url,
            settings.kira_api_key,
            settings.kira_model,
            settings.kira_timeout_seconds,
        )
        return {
            "ok": True,
            "name": "KIRA",
            "role": "POLO AI small language model",
            "configured": client.configured,
            "provider": "Hugging Face Inference Providers",
            "model": settings.kira_model,
            "endpoint_configured": bool(settings.kira_api_base_url),
            "api_key_configured": bool(settings.kira_api_key),
        }

    @app.post("/api/v1/kira/chat")
    def kira_chat(request: KiraChatRequest) -> dict:
        client = KiraClient(
            settings.kira_api_base_url,
            settings.kira_api_key,
            settings.kira_model,
            settings.kira_timeout_seconds,
        )
        try:
            answer = client.chat(request.message, request.max_tokens)
            return {"ok": True, "name": "KIRA", "model": settings.kira_model, "response": answer}
        except KiraError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/v1/video/diagnostics")
    def video_diagnostics() -> dict:
        engine = ComfyUIEngine(
            settings.comfyui_url,
            settings.comfyui_workflow,
            settings.video_output_dir,
            timeout_seconds=5,
        )
        result = engine.diagnostics()
        result["ok"] = bool(result.get("comfyui_available") and result.get("workflow_exists"))
        return result

    @app.post("/api/v1/video/inspect")
    def inspect_generated_video(file: UploadFile = File(...)) -> dict:
        """Inspect an uploaded render for technical defects; semantic review is not yet enabled."""
        allowed_types = {"video/mp4", "video/webm", "video/quicktime", "application/octet-stream"}
        if file.content_type and file.content_type.lower() not in allowed_types:
            raise HTTPException(status_code=415, detail="Upload an MP4, WebM or MOV video.")
        suffix = Path(file.filename or "upload.mp4").suffix.lower()
        if suffix not in {".mp4", ".webm", ".mov", ".mkv"}:
            suffix = ".mp4"
        temporary_path = None
        total = 0
        try:
            with tempfile.NamedTemporaryFile(prefix="polo-inspect-", suffix=suffix, delete=False) as temporary:
                temporary_path = Path(temporary.name)
                while True:
                    chunk = file.file.read(1024 * 1024)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > 100 * 1024 * 1024:
                        raise HTTPException(status_code=413, detail="Video exceeds the 100 MB V1 upload limit.")
                    temporary.write(chunk)
            return inspect_video(temporary_path)
        except VideoInspectionError as exc:
            status = 503 if "FFprobe is unavailable" in str(exc) else 422
            raise HTTPException(status_code=status, detail=str(exc)) from exc
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
            file.file.close()

    @app.post("/api/v1/plan")
    def plan_story(request: PlanRequest) -> dict:
        try:
            result = get_planner().plan(request)
            return {
                "ok": True,
                "plan": result.plan,
                "polo": {
                    "version": "1.1.0",
                    "planner_mode": result.planner_mode,
                    "planner_provider": result.planner_provider,
                    "repair_attempts": result.repair_attempts,
                    "fallback_used": result.fallback_used,
                    "reviewers": result.reviewers,
                    "warnings": result.warnings,
                },
            }
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"Story planning failed safely: {str(exc)[:600]}") from exc

    @app.post("/api/v1/jobs/plan", status_code=202)
    def create_plan_job(request: PlanRequest) -> dict:
        job_id = memory.create_job(request.project_id, "plan", request.model_dump())
        return {
            "ok": True,
            "job_id": job_id,
            "status": "queued",
            "message": "The request is saved. Start the POLO worker to process the queue.",
        }

    @app.post("/api/v1/jobs/render-scene", status_code=202)
    def create_render_scene_job(request: VideoSceneRequest) -> dict:
        job_id = memory.create_job(request.project_id, "render_scene", request.model_dump())
        return {
            "ok": True,
            "job_id": job_id,
            "status": "queued",
            "message": "The render request is saved. The POLO worker will submit it to your configured local ComfyUI workflow.",
        }

    @app.post("/api/v1/jobs/render-story", status_code=202)
    def create_render_story_job(request: PlanRequest) -> dict:
        job_id = memory.create_job(request.project_id, "render_story", request.model_dump())
        return {
            "ok": True,
            "job_id": job_id,
            "status": "queued",
            "message": "Full story job saved. POLO will plan scenes, render them sequentially, and assemble clips when ffmpeg is available.",
        }


    @app.get("/api/v1/jobs/{job_id}")
    def get_job(job_id: str) -> dict:
        job = memory.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        return {"ok": True, "job": job}

    @app.get("/api/v1/projects/{project_id}/backup/export")
    def export_project_backup(project_id: str):
        try:
            backup = memory.export_project(project_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return JSONResponse(
            content=backup,
            headers={"Content-Disposition": f'attachment; filename="polo-{project_id}-backup-v1.json"'},
        )

    @app.post("/api/v1/projects/backup/import")
    def import_project_backup(body: dict) -> dict:
        try:
            project_id = memory.import_project(body)
        except (ValueError, TypeError) as exc:
            raise HTTPException(status_code=400, detail=f"Backup import rejected safely: {str(exc)[:1000]}") from exc
        return {"ok": True, "project_id": project_id, "restored": True, "jobs_restored": 0}

    @app.get("/api/v1/projects/{project_id}/characters")
    def list_characters(project_id: str) -> dict:
        return {"ok": True, "characters": [item.model_dump() for item in memory.list_characters(project_id)]}

    @app.post("/api/v1/projects/{project_id}/characters")
    def save_character(project_id: str, body: CharacterCreate) -> dict:
        try:
            card = memory.save_character(project_id, body.character, body.allow_identity_update)
            return {"ok": True, "character": card.model_dump()}
        except ContinuityConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.get("/api/v1/projects/{project_id}/memory")
    def get_memory(project_id: str) -> dict:
        return {"ok": True, "memory": memory.get_context(project_id), "story_state": memory.get_story_state(project_id)}

    @app.get("/api/v1/projects/{project_id}/context")
    def retrieve_project_context(project_id: str, q: str = "", limit: int = 20) -> dict:
        if limit < 1 or limit > 100:
            raise HTTPException(status_code=422, detail="limit must be between 1 and 100")
        return {"ok": True, "context": memory.retrieve_context(project_id, q, limit)}

    @app.get("/api/v1/projects/{project_id}/story-state")
    def get_story_state(project_id: str) -> dict:
        state = memory.get_story_state(project_id)
        if state is None:
            raise HTTPException(status_code=404, detail="Story state not found.")
        return {"ok": True, "story_state": state}

    @app.post("/api/v1/projects/{project_id}/memory/notes")
    def add_memory_note(project_id: str, body: MemoryNoteCreate) -> dict:
        note_id = memory.add_note(project_id, body.note)
        return JSONResponse(status_code=201, content={"ok": True, "note_id": note_id})

    return app


app = create_app()

"""Self-hosted ComfyUI workflow adapter; no paid video API is used."""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any


class VideoEngineError(RuntimeError):
    pass


class ComfyUIEngine:
    """Runs an exported ComfyUI API workflow containing {{PROMPT}} placeholders.

    Export the workflow using ComfyUI's API-format workflow export. The workflow
    must save a video file; POLO downloads the completed output to its output dir.
    """

    def __init__(self, base_url: str, workflow_path: str, output_dir: str = "outputs",
                 timeout_seconds: int = 1800, poll_seconds: float = 2.0):
        self.base_url = base_url.rstrip("/")
        self.workflow_path = Path(workflow_path)
        self.output_dir = Path(output_dir)
        self.timeout_seconds = timeout_seconds
        self.poll_seconds = poll_seconds

    @staticmethod
    def _replace(value: Any, bindings: dict[str, Any]) -> Any:
        if isinstance(value, dict):
            return {key: ComfyUIEngine._replace(item, bindings) for key, item in value.items()}
        if isinstance(value, list):
            return [ComfyUIEngine._replace(item, bindings) for item in value]
        if isinstance(value, str):
            token = value.strip()
            if token.startswith("{{") and token.endswith("}}"):
                key = token[2:-2]
                if key in bindings:
                    return bindings[key]
            for key, replacement in bindings.items():
                if isinstance(replacement, (str, int, float)):
                    value = value.replace("{{" + key + "}}", str(replacement))
            return value
        return value

    @staticmethod
    def _find_unresolved_tokens(value: Any) -> list[str]:
        """Find {{TOKEN}} placeholders left behind after workflow binding."""
        found: set[str] = set()
        pattern = re.compile(r"\{\{([A-Z0-9_]+)\}\}")

        def visit(item: Any) -> None:
            if isinstance(item, dict):
                for child in item.values():
                    visit(child)
            elif isinstance(item, list):
                for child in item:
                    visit(child)
            elif isinstance(item, str):
                found.update(pattern.findall(item))

        visit(value)
        return sorted(found)

    def _json_request(self, path: str, payload: dict | None = None, request_timeout: float | None = None) -> dict:
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            self.base_url + path, data=data,
            headers={"Content-Type": "application/json"} if data else {},
            method="POST" if data else "GET",
        )
        try:
            timeout = min(self.timeout_seconds, 30) if request_timeout is None else max(0.1, min(float(request_timeout), 30))
            with urllib.request.urlopen(req, timeout=timeout) as response:
                result = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            raise VideoEngineError(f"ComfyUI request failed: {exc}") from exc
        if not isinstance(result, dict):
            raise VideoEngineError("ComfyUI returned an unexpected response.")
        return result

    def submit_workflow(
        self, prompt: str, negative_prompt: str = "", seed: int = 0,
        bindings: dict[str, Any] | None = None,
    ) -> str:
        if not self.workflow_path.is_file():
            raise VideoEngineError(f"Workflow file not found: {self.workflow_path}")
        try:
            workflow = json.loads(self.workflow_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise VideoEngineError(f"Could not read the ComfyUI workflow: {exc}") from exc
        if not isinstance(workflow, dict):
            raise VideoEngineError("ComfyUI API workflow must be a JSON object.")
        values = dict(bindings or {})
        # Core prompt values are reserved and cannot be accidentally overridden.
        values.update({"PROMPT": prompt, "NEGATIVE_PROMPT": negative_prompt, "SEED": seed})
        workflow = self._replace(workflow, values)
        unresolved = self._find_unresolved_tokens(workflow)
        if unresolved:
            raise VideoEngineError(
                "Workflow has unbound POLO placeholders: " + ", ".join(unresolved[:20])
            )
        response = self._json_request("/prompt", {"prompt": workflow})
        prompt_id = response.get("prompt_id")
        if not isinstance(prompt_id, str) or not prompt_id:
            details = response.get("error") or response.get("node_errors") or response
            raise VideoEngineError(f"ComfyUI rejected the workflow: {str(details)[:1200]}")
        return prompt_id

    def submit_scene(
        self, prompt: str, negative_prompt: str = "", seed: int = 0,
        bindings: dict[str, Any] | None = None,
    ) -> dict:
        prompt_id = self.submit_workflow(prompt, negative_prompt, seed, bindings)
        return self.wait_for_video(prompt_id)

    def diagnostics(self) -> dict[str, Any]:
        """Return quick local ComfyUI connectivity and workflow-file diagnostics."""
        result: dict[str, Any] = {
            "workflow_path": str(self.workflow_path),
            "workflow_exists": self.workflow_path.is_file(),
            "comfyui_available": False,
        }
        try:
            stats = self._json_request("/system_stats", request_timeout=5)
            result["comfyui_available"] = True
            result["system_stats_received"] = bool(stats)
        except VideoEngineError as exc:
            result["warning"] = str(exc)[:500]
        return result

    def wait_for_video(self, prompt_id: str) -> dict:
        deadline = time.monotonic() + self.timeout_seconds
        while time.monotonic() < deadline:
            history = self._json_request("/history/" + urllib.parse.quote(prompt_id, safe=""))
            item = history.get(prompt_id)
            if isinstance(item, dict):
                status = item.get("status", {})
                if isinstance(status, dict) and status.get("status_str") == "error":
                    raise VideoEngineError("ComfyUI reported a workflow error.")
                outputs = item.get("outputs", {})
                files = self._find_video_files(outputs)
                if files:
                    saved = [self._download_file(file_info) for file_info in files]
                    return {"prompt_id": prompt_id, "files": saved, "status": "completed"}
            time.sleep(self.poll_seconds)
        raise VideoEngineError(f"ComfyUI video render timed out after {self.timeout_seconds} seconds.")

    @staticmethod
    def _find_video_files(outputs: Any) -> list[dict[str, str]]:
        found: list[dict[str, str]] = []
        if not isinstance(outputs, dict):
            return found
        video_extensions = {".mp4", ".webm", ".mov", ".mkv", ".gif"}
        for node_output in outputs.values():
            if not isinstance(node_output, dict):
                continue
            for key in ("videos", "gifs", "images"):
                entries = node_output.get(key, [])
                if isinstance(entries, list):
                    for entry in entries:
                        if not isinstance(entry, dict) or not entry.get("filename"):
                            continue
                        filename = str(entry["filename"])
                        # Some custom video nodes expose their video artifact in `images`.
                        if key == "images" and Path(filename).suffix.lower() not in video_extensions:
                            continue
                        item = {
                            "filename": filename,
                            "subfolder": str(entry.get("subfolder", "")),
                            "type": str(entry.get("type", "output")),
                        }
                        if item not in found:
                            found.append(item)
        return found

    def _download_file(self, file_info: dict[str, str]) -> str:
        query = urllib.parse.urlencode(file_info)
        req = urllib.request.Request(self.base_url + "/view?" + query)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        safe_name = re.sub(r"[^a-zA-Z0-9_.-]", "_", Path(file_info["filename"]).name)
        destination = self.output_dir / f"{uuid.uuid4().hex[:10]}_{safe_name}"
        try:
            with urllib.request.urlopen(req, timeout=60) as response:
                data = response.read()
            if not data:
                raise VideoEngineError("ComfyUI returned an empty video file.")
            destination.write_bytes(data)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise VideoEngineError(f"Could not download the rendered video: {exc}") from exc
        return str(destination)

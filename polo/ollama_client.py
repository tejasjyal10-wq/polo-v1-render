"""Small dependency-free client for a local Ollama server."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any


class LocalModelError(RuntimeError):
    pass


class OllamaClient:
    def __init__(self, base_url: str, model: str, timeout_seconds: int = 180):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds

    def _request(self, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        body = None if payload is None else json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            self.base_url + path,
            data=body,
            headers={"Content-Type": "application/json"} if body is not None else {},
            method="POST" if body is not None else "GET",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                parsed = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
            raise LocalModelError(f"Local model request failed: {exc}") from exc
        if not isinstance(parsed, dict):
            raise LocalModelError("Local model returned an unexpected response format.")
        return parsed

    def chat_json(self, system_prompt: str, user_prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        response = self._request(
            "/api/chat",
            {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "stream": False,
                "format": schema,
                "options": {"temperature": 0.2},
            },
        )
        content = response.get("message", {}).get("content")
        if not isinstance(content, str) or not content.strip():
            raise LocalModelError("Local model returned an empty message.")
        try:
            value = json.loads(content)
        except json.JSONDecodeError as exc:
            raise LocalModelError("Local model returned invalid JSON despite structured output mode.") from exc
        if not isinstance(value, dict):
            raise LocalModelError("Local model JSON response must be an object.")
        return value

    def list_models(self) -> list[str]:
        response = self._request("/api/tags")
        models = response.get("models", [])
        if not isinstance(models, list):
            return []
        return [str(item.get("name", "")) for item in models if isinstance(item, dict) and item.get("name")]

    def is_available(self) -> bool:
        try:
            self.list_models()
            return True
        except LocalModelError:
            return False

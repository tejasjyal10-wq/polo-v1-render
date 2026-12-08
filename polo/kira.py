"""KIRA: POLO's OpenAI-compatible inference adapter."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from .ollama_client import LocalModelError


class KiraError(LocalModelError):
    """Raised when KIRA cannot complete an inference request."""


class KiraClient:
    def __init__(self, base_url: str, api_key: str, model: str, timeout_seconds: int = 45):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key.strip()
        self.model = model
        self.timeout_seconds = timeout_seconds

    @property
    def configured(self) -> bool:
        return bool(self.api_key and self.model and self.base_url)

    def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int = 400,
        temperature: float = 0.3,
    ) -> dict[str, Any]:
        if not self.configured:
            raise KiraError("KIRA is not configured. Add KIRA_API_KEY (or HF_TOKEN) in the deployment environment.")
        bounded_tokens = max(32, min(800, int(max_tokens)))
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": max(0.0, min(1.0, float(temperature))),
            "max_tokens": bounded_tokens,
            "stream": False,
        }
        request = urllib.request.Request(
            self.base_url + "/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                result = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise KiraError(
                f"KIRA provider returned HTTP {exc.code}. Check model availability and provider access."
            ) from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
            raise KiraError("KIRA provider could not be reached or returned invalid JSON.") from exc

        choices = result.get("choices") if isinstance(result, dict) else None
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise KiraError("KIRA provider returned no completion.")
        choice = choices[0]
        message = choice.get("message") or {}
        content = message.get("content") if isinstance(message, dict) else None
        if isinstance(content, list):
            content = "".join(
                str(part.get("text", "")) if isinstance(part, dict) else str(part)
                for part in content
            )
        if not isinstance(content, str) or not content.strip():
            raise KiraError("KIRA returned an empty response.")
        return {
            "content": content.strip(),
            "finish_reason": choice.get("finish_reason"),
            "model": result.get("model", self.model),
            "usage": result.get("usage") if isinstance(result, dict) else None,
        }

    def chat(self, message: str, max_tokens: int = 400) -> str:
        result = self.complete(
            "You are KIRA, POLO AI's small language model. Handle concise assistance and lightweight reasoning. "
            "Be clear about uncertainty. Do not claim to have tools or access you do not have.",
            message,
            max_tokens=max_tokens,
            temperature=0.3,
        )
        return result["content"]

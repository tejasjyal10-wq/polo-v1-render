"""KIRA: POLO's small-model inference adapter (OpenAI-compatible API)."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any


class KiraError(RuntimeError):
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

    def chat(self, message: str, max_tokens: int = 400) -> str:
        if not self.configured:
            raise KiraError("KIRA is not configured. Add KIRA_API_KEY (or HF_TOKEN) in the deployment environment.")
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are KIRA, POLO AI's small language model. "
                        "You handle concise assistance and lightweight reasoning. "
                        "Be clear about uncertainty. Do not claim to have tools or access you do not have."
                    ),
                },
                {"role": "user", "content": message},
            ],
            "temperature": 0.3,
            "max_tokens": max_tokens,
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
            # Do not expose provider response bodies or credentials in API errors.
            raise KiraError(f"KIRA provider returned HTTP {exc.code}. Check model availability and provider access.") from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
            raise KiraError("KIRA provider could not be reached or returned invalid JSON.") from exc

        choices = result.get("choices") if isinstance(result, dict) else None
        if not isinstance(choices, list) or not choices:
            raise KiraError("KIRA provider returned no completion.")
        content = choices[0].get("message", {}).get("content") if isinstance(choices[0], dict) else None
        if not isinstance(content, str) or not content.strip():
            raise KiraError("KIRA returned an empty response.")
        return content.strip()

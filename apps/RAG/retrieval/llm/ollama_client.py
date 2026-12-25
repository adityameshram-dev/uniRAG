from __future__ import annotations

import json
import logging
import socket
import urllib.error
import urllib.request
from typing import Any

from apps.RAG.retrieval.exceptions import (
    LLMConnectionError,
    LLMResponseError,
    LLMTimeoutError,
)

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "http://localhost:11434"
DEFAULT_MODEL = "qwen3:1.7b"
DEFAULT_TIMEOUT = 90  # seconds

DEFAULT_GENERATION_OPTIONS = {
    "temperature": 0.2,
    "top_p": 0.8,
    "repeat_penalty": 1.15,
    "num_predict": 180,
    "num_ctx": 4096,
}

class OllamaClient:

    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        model: str = DEFAULT_MODEL,
        timeout: int = DEFAULT_TIMEOUT,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        if self.timeout <= 0:
            raise ValueError("timeout must be greater than zero.")
        self.generate_url = f"{self.base_url}/api/generate"

    def generate(
        self,
        prompt: str,
        *,
        think: bool | str | None = None,
        request_timeout: float | None = None,
        **options: Any,
    ) -> str:
        timeout = self.timeout if request_timeout is None else request_timeout
        if timeout <= 0:
            raise ValueError("request_timeout must be greater than zero.")

        generation_options = {
            **DEFAULT_GENERATION_OPTIONS,
            **options,
        }
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": generation_options,
        }

        if think is not None:
            payload["think"] = think

        body = json.dumps(payload).encode("utf-8")

        request = urllib.request.Request(
            self.generate_url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        logger.info(
            "Sending prompt to Ollama (%s, model=%s, timeout=%ss).",
            self.generate_url,
            self.model,
            timeout,
        )

        try:
            with urllib.request.urlopen(request, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            try:
                raw_error = exc.read().decode("utf-8", errors="replace")
            except (TimeoutError, socket.timeout) as read_exc:
                raise LLMTimeoutError(
                    f"Ollama request timed out after {timeout}s."
                ) from read_exc
            try:
                error_data = json.loads(raw_error)
            except json.JSONDecodeError:
                error_data = {}
            message = (
                error_data.get("error")
                if isinstance(error_data, dict)
                else None
            )
            raise LLMResponseError(
                f"Ollama returned HTTP {exc.code}"
                + (f": {message}" if message else ".")
            ) from exc
        except urllib.error.URLError as exc:
            reason = getattr(exc, "reason", None)
            if isinstance(reason, (TimeoutError, socket.timeout)):
                raise LLMTimeoutError(
                    f"Ollama request timed out after {timeout}s."
                ) from exc
            raise LLMConnectionError(
                f"Ollama connection failed: {reason or exc}"
            ) from exc
        except (TimeoutError, socket.timeout) as exc:
            raise LLMTimeoutError(
                f"Ollama request timed out after {timeout}s."
            ) from exc
        except UnicodeDecodeError as exc:
            raise LLMResponseError(
                "Ollama returned a response that is not valid UTF-8."
            ) from exc
        except OSError as exc:
            raise LLMConnectionError(
                f"Ollama response could not be read: {exc}"
            ) from exc

        return self._parse_response(raw)

    @staticmethod
    def _parse_response(raw: str) -> str:
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise LLMResponseError(
                "Ollama returned an invalid JSON response."
            ) from exc

        if not isinstance(data, dict):
            raise LLMResponseError(
                "Ollama returned a JSON response with an unexpected shape."
            )

        response = data.get("response")
        if response is None:
            error = data.get("error")
            if error:
                raise LLMResponseError(f"Ollama error: {error}")
            raise LLMResponseError(
                "Ollama response did not contain a 'response' field."
            )

        if not isinstance(response, str):
            raise LLMResponseError(
                "Ollama response field must contain text."
            )

        text = response.strip()
        if not text:
            raise LLMResponseError("Ollama returned an empty response.")

        logger.info("Ollama response received (%d chars).", len(text))
        return text


def get_ollama_client(
    base_url: str = DEFAULT_BASE_URL,
    model: str = DEFAULT_MODEL,
    timeout: int = DEFAULT_TIMEOUT,
) -> OllamaClient:
    """Return a configured :class:`OllamaClient` (no caching — stateless)."""
    return OllamaClient(base_url=base_url, model=model, timeout=timeout)

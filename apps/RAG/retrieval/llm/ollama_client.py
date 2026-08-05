"""
Step 8 — Ollama client.

A small, reusable client for a local Ollama server that:

* Supports the ``llama3``, ``mistral`` and ``gemma`` model families
  (any model tag available locally works, since we pass the tag through).
* Handles timeouts and connection errors with typed exceptions.
* Returns plain text responses (no streaming) to keep CPU/memory low.
* Uses only the Python standard library (``urllib``), so no new
  dependency is required.
"""

from __future__ import annotations

import json
import logging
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
DEFAULT_TIMEOUT = 120  # seconds

# Models this client is designed to work with out of the box.
SUPPORTED_MODELS = ("llama3", "mistral", "gemma")


class OllamaClient:
    """
    Client for the Ollama ``/api/generate`` endpoint.

    Parameters
    ----------
    base_url : str
        Ollama server base URL (default ``http://localhost:11434``).
    model : str
        Model tag, e.g. ``llama3``, ``mistral``, ``gemma``.
    timeout : int
        Request timeout in seconds.
    """

    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        model: str = DEFAULT_MODEL,
        timeout: int = DEFAULT_TIMEOUT,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.generate_url = f"{self.base_url}/api/generate"

    def generate(self, prompt: str, **options: Any) -> str:
        """
        Send a prompt to Ollama and return the plain-text completion.

        Parameters
        ----------
        prompt : str
            The full prompt to send.
        **options
            Optional overrides forwarded to Ollama (e.g. ``temperature``,
            ``top_p``, ``num_predict``).

        Returns
        -------
        str
            The model's plain-text response.

        Raises
        ------
        LLMTimeoutError
            If the request exceeds ``self.timeout``.
        LLMConnectionError
            If Ollama is offline / unreachable.
        LLMResponseError
            If the response is empty or malformed.
        """
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": options or {},
        }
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
            self.timeout,
        )

        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8")
        except urllib.error.URLError as exc:
            reason = getattr(exc, "reason", None)
            if isinstance(reason, TimeoutError):
                raise LLMTimeoutError(
                    f"Ollama request timed out after {self.timeout}s."
                ) from exc
            raise LLMConnectionError(
                f"Ollama connection failed: {reason or exc}"
            ) from exc
        except TimeoutError as exc:
            raise LLMTimeoutError(
                f"Ollama request timed out after {self.timeout}s."
            ) from exc

        return self._parse_response(raw)

    # -- Helpers ---------------------------------------------------------

    @staticmethod
    def _parse_response(raw: str) -> str:
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise LLMResponseError(
                "Ollama returned an invalid JSON response."
            ) from exc

        response = data.get("response")
        if response is None:
            error = data.get("error")
            if error:
                raise LLMResponseError(f"Ollama error: {error}")
            raise LLMResponseError(
                "Ollama response did not contain a 'response' field."
            )

        text = str(response).strip()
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


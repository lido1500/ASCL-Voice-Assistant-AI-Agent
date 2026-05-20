"""Async, streaming-capable Ollama HTTP client.

We speak /api/chat directly rather than through a wrapper library so:
    - Python 3.8 compatibility is trivial.
    - Streaming cancellation is clean.
    - We own error handling and retries.
"""
from __future__ import annotations

import asyncio
import json
from typing import AsyncIterator, Dict, List, Optional

import httpx
from tenacity import (AsyncRetrying, retry_if_exception_type,
                      stop_after_attempt, wait_exponential)

from ..exceptions import LLMError
from ..logging_setup import get_logger
from ..settings import get_settings

_logger = get_logger(__name__)


class OllamaClient:
    def __init__(self) -> None:
        s = get_settings()
        self._base = s.ollama_base_url.rstrip("/")
        self._timeout = httpx.Timeout(s.llm_request_timeout, connect=5.0)
        self._client = httpx.AsyncClient(timeout=self._timeout)
        self._model = s.llm_model
        self._fallback = s.llm_fallback_model
        self._temp = s.llm_temperature
        self._num_predict = s.llm_num_predict

    async def aclose(self) -> None:
        await self._client.aclose()

    async def ping(self) -> bool:
        try:
            r = await self._client.get(f"{self._base}/api/tags")
            return r.status_code == 200
        except Exception:
            return False

    async def ensure_model_loaded(self, model: Optional[str] = None) -> None:
        """Send an empty prompt to force Ollama to load the model into VRAM."""
        m = model or self._model
        try:
            await self._client.post(
                f"{self._base}/api/generate",
                json={"model": m, "prompt": "", "stream": False,
                      "options": {"num_predict": 1}},
            )
        except Exception as e:
            _logger.warning("ensure_model_loaded_failed", model=m, error=str(e))

    def _payload(
        self,
        messages: List[Dict],
        stream: bool,
        model: Optional[str] = None,
    ) -> Dict:
        return {
            "model": model or self._model,
            "messages": messages,
            "stream": stream,
            "options": {
                "temperature": self._temp,
                "num_predict": self._num_predict,
            },
        }

    async def chat(self, messages: List[Dict]) -> str:
        """Non-streaming completion. Returns the full reply string."""
        last_err: Optional[Exception] = None
        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(2),
            wait=wait_exponential(multiplier=0.5, min=0.5, max=3),
            retry=retry_if_exception_type((httpx.TransportError, LLMError)),
            reraise=True,
        ):
            with attempt:
                try:
                    r = await self._client.post(
                        f"{self._base}/api/chat",
                        json=self._payload(messages, stream=False),
                    )
                except httpx.TransportError as e:
                    last_err = e
                    raise
                if r.status_code != 200:
                    last_err = LLMError(
                        f"ollama {r.status_code}: {r.text[:200]}"
                    )
                    raise last_err
                data = r.json()
                return data.get("message", {}).get("content", "")
        raise LLMError(str(last_err) if last_err else "unknown ollama error")

    async def chat_stream(
        self, messages: List[Dict]
    ) -> AsyncIterator[str]:
        """Streaming. Yields content deltas as they arrive."""
        async with self._client.stream(
            "POST",
            f"{self._base}/api/chat",
            json=self._payload(messages, stream=True),
        ) as r:
            if r.status_code != 200:
                body = await r.aread()
                raise LLMError(
                    f"ollama {r.status_code}: {body[:200]!r}"
                )
            async for line in r.aiter_lines():
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                chunk = obj.get("message", {}).get("content", "")
                if chunk:
                    yield chunk
                if obj.get("done"):
                    break


_instance: Optional[OllamaClient] = None


def get_ollama_client() -> OllamaClient:
    global _instance
    if _instance is None:
        _instance = OllamaClient()
    return _instance

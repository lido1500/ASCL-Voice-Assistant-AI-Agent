"""Chat routes — patched to expose verifier metadata to the kiosk UI.

Changes vs upstream:
  - Times the request and reports `latency_ms` in the response.
  - Forwards `decision_path` and `cache_hit` from the agent if present.
  - Falls back to a sensible decision_path if the agent doesn't expose one
    (older AgentAnswer dataclasses without these attributes still work).
"""
from __future__ import annotations

import time

from fastapi import APIRouter, HTTPException

from ..core.language import detect_language
from ..core.session import SessionStore
from ..core.types import Language
from ..llm.agent import AgentPipeline
from ..logging_setup import get_logger
from .schemas import ChatRequest, ChatResponse

_logger = get_logger(__name__)


def make_chat_router(
    agent: AgentPipeline,
    sessions: SessionStore,
) -> APIRouter:
    router = APIRouter(prefix="/v1", tags=["chat"])

    @router.post("/chat", response_model=ChatResponse)
    async def chat(req: ChatRequest) -> ChatResponse:
        # Resolve language hint --------------------------------------------
        if req.language and req.language != "auto":
            try:
                lang_hint = Language(req.language)
            except ValueError:
                raise HTTPException(
                    status_code=400, detail="invalid language",
                )
        else:
            lang_hint = detect_language(req.message)

        session = await sessions.get_or_create(req.session_id)

        # Run the agent and time it ----------------------------------------
        t0 = time.perf_counter()
        try:
            ans = await agent.answer(session, req.message, lang_hint)
        except Exception as e:
            _logger.exception("chat_failed", session=session.id)
            raise HTTPException(
                status_code=500, detail=f"agent error: {e}",
            ) from e
        latency_ms = int((time.perf_counter() - t0) * 1000)

        # Extract optional metadata (backward-tolerant) --------------------
        cache_hit = bool(getattr(ans, "cache_hit", False))
        decision_path = getattr(ans, "decision_path", None)

        # If the agent didn't surface a decision_path, derive a useful one:
        if not decision_path:
            if cache_hit:
                decision_path = "cache_hit"
            elif ans.grounded:
                decision_path = "llm_judged"
            else:
                decision_path = "retrieval_below_threshold"
        elif cache_hit and decision_path != "cache_hit":
            # Cache hits don't reach the verifier; surface that to the UI.
            decision_path = "cache_hit"

        return ChatResponse(
            session_id=session.id,
            reply=ans.text,
            language=ans.language.value,
            grounded=ans.grounded,
            sources=list(ans.sources or []),
            decision_path=decision_path,
            cache_hit=cache_hit,
            latency_ms=latency_ms,
        )

    return router

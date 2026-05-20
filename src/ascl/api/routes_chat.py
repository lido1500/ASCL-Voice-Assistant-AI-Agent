"""Chat routes. Created via a factory so FastAPI can inject the shared
AgentPipeline and SessionStore singletons.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ..core.language import detect_language
from ..core.session import SessionStore
from ..core.types import Language
from ..llm.agent import AgentPipeline
from ..logging_setup import get_logger
from .schemas import ChatRequest, ChatResponse

_logger = get_logger(__name__)


def make_chat_router(
    agent: AgentPipeline, sessions: SessionStore,
) -> APIRouter:
    router = APIRouter(prefix="/v1", tags=["chat"])

    @router.post("/chat", response_model=ChatResponse)
    async def chat(req: ChatRequest) -> ChatResponse:
        if req.language and req.language != "auto":
            try:
                lang_hint = Language(req.language)
            except ValueError:
                raise HTTPException(status_code=400,
                                    detail="invalid language")
        else:
            lang_hint = detect_language(req.message)

        session = await sessions.get_or_create(req.session_id)
        try:
            ans = await agent.answer(session, req.message, lang_hint)
        except Exception as e:
            _logger.exception("chat_failed", session=session.id)
            raise HTTPException(
                status_code=500, detail=f"agent error: {e}",
            ) from e

        return ChatResponse(
            session_id=session.id,
            reply=ans.text,
            language=ans.language.value,
            grounded=ans.grounded,
            sources=ans.sources,
        )

    return router

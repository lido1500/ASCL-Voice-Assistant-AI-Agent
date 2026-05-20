"""Liveness + readiness probes."""
from __future__ import annotations

from fastapi import APIRouter

from ..llm.ollama_client import get_ollama_client
from ..rag.vectorstore import get_vectorstore
from ..settings import get_settings
from .schemas import HealthResponse


def make_health_router() -> APIRouter:
    router = APIRouter(tags=["health"])

    @router.get("/healthz", response_model=HealthResponse)
    async def healthz() -> HealthResponse:
        details = {}
        s = get_settings()

        try:
            details["ollama"] = await get_ollama_client().ping()
        except Exception as e:
            details["ollama"] = False
            details["ollama_error"] = str(e)

        try:
            count = get_vectorstore().count()
            details["chroma_count"] = count
            details["chroma_ok"] = count > 0
        except Exception as e:
            details["chroma_ok"] = False
            details["chroma_error"] = str(e)

        details["model"] = s.llm_model
        details["embedding_model"] = s.embedding_model

        ok = details.get("ollama") is True and details.get("chroma_ok") is True
        return HealthResponse(
            status="ok" if ok else "degraded",
            details=details,
        )

    @router.get("/livez")
    async def livez() -> dict:
        # Unlike /healthz, this never touches external services.
        return {"status": "alive"}

    return router

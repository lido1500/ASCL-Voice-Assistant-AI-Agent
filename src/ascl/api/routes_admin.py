"""Admin routes. All require the X-Admin-Token header."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from ..rag.ingest import ingest_directory
from ..rag.vectorstore import get_vectorstore
from .deps import require_admin
from .schemas import IngestResponse


def make_admin_router() -> APIRouter:
    router = APIRouter(
        prefix="/admin",
        tags=["admin"],
        dependencies=[Depends(require_admin)],
    )

    @router.post("/ingest", response_model=IngestResponse)
    async def ingest(clear: bool = False) -> IngestResponse:
        totals = ingest_directory(clear_first=clear)
        return IngestResponse(
            files=totals["files"],
            chunks=totals["chunks"],
            total_in_db=get_vectorstore().count(),
        )

    @router.post("/reindex", response_model=IngestResponse)
    async def reindex() -> IngestResponse:
        totals = ingest_directory(clear_first=True)
        return IngestResponse(
            files=totals["files"],
            chunks=totals["chunks"],
            total_in_db=get_vectorstore().count(),
        )

    return router

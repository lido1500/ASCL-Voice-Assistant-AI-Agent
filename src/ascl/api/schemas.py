"""Pydantic request/response schemas."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    session_id: Optional[str] = None
    message: str = Field(..., min_length=1, max_length=2000)
    language: Optional[str] = Field(
        None,
        pattern="^(ar|en|auto)$",
        description="'ar', 'en', or 'auto' (default)",
    )


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    language: str
    grounded: bool
    sources: List[str] = Field(default_factory=list)


class IngestResponse(BaseModel):
    files: int
    chunks: int
    total_in_db: int


class HealthResponse(BaseModel):
    status: str
    details: Dict[str, Any]

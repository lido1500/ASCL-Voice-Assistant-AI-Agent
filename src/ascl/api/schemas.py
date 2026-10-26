"""API request/response schemas (Pydantic v2-compatible).

This file is the patched version that exposes verifier and cache metadata
to the kiosk UI:

  - ChatResponse now carries optional `decision_path`, `latency_ms`, and
    `cache_hit` fields so the front-end can render decision-path badges
    and latency pills.
  - VoiceResponse is the new model for POST /v1/voice (included for OpenAPI
    discoverability; the route itself returns dict for flexibility).

Backward-compatible: existing API consumers that ignore the new fields
continue to work unchanged.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Chat
# ---------------------------------------------------------------------------

class ChatRequest(BaseModel):
    session_id: Optional[str] = None
    message: str = Field(..., min_length=1, max_length=4000)
    language: Optional[str] = "auto"      # 'auto' | 'en' | 'ar'


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    language: str
    grounded: bool
    sources: List[str] = Field(default_factory=list)

    # ---- New optional metadata (kiosk-friendly) ---------------------------
    decision_path: Optional[str] = Field(
        default=None,
        description=(
            "Verifier decision-path label, one of: "
            "'llm_judged', 'rejection_below_threshold', "
            "'rejection_overridden_incomplete', 'rejection_overridden_vague', "
            "'refusal_shortcircuit', 'privacy_short_circuit', "
            "'retrieval_below_threshold', 'cache_hit', "
            "'disabled', 'empty', 'error', 'unparseable'"
        ),
    )
    latency_ms: Optional[int] = Field(
        default=None,
        description="Wall-clock latency from receipt of request to ready-to-return.",
    )
    cache_hit: Optional[bool] = Field(
        default=None,
        description="Whether the answer was served from the FAQ cache.",
    )


# ---------------------------------------------------------------------------
# Voice
# ---------------------------------------------------------------------------

class VoiceResponse(BaseModel):
    """Response model for POST /v1/voice. The route returns dict directly
    so we don't have to enforce strict validation on every keystroke; this
    model exists for OpenAPI documentation only."""
    session_id: str
    transcript: str
    reply: str
    language: str
    grounded: bool
    sources: List[str] = Field(default_factory=list)
    decision_path: Optional[str] = None
    cache_hit: Optional[bool] = None
    latency_ms: Optional[int] = None
    audio_b64: str = Field(
        default="",
        description="Base64-encoded WAV of the spoken reply for browser playback.",
    )


# ---------------------------------------------------------------------------
# Admin / Health (unchanged from upstream)
# ---------------------------------------------------------------------------

class IngestResponse(BaseModel):
    files: int
    chunks: int
    total_in_db: int


class HealthResponse(BaseModel):
    status: str
    details: Dict[str, Any]

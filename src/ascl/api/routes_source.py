"""Source-preview route: GET /v1/source/{name} — returns the raw markdown
content of a knowledge-base file, restricted to the configured KB directory.

Used by the kiosk citation panel: when a visitor taps a source pill, this
route serves the chunk content (as plain markdown) so the side panel can
render a preview.

Security:
  - Only paths inside settings.knowledge_dir are served.
  - .. and absolute-path attempts are rejected.
  - Files outside the active KB never leave the server.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from ..logging_setup import get_logger
from ..settings import get_settings

_logger = get_logger(__name__)


def make_source_router() -> APIRouter:
    router = APIRouter(prefix="/v1", tags=["sources"])
    settings = get_settings()

    @router.get("/source/{name}")
    async def get_source(
        name: str,
        lang: Optional[str] = Query("en", pattern="^(en|ar)$"),
    ) -> dict:
        # Sanitize filename
        safe = name.strip()
        if "/" in safe or "\\" in safe or ".." in safe or safe.startswith("."):
            raise HTTPException(status_code=400, detail="invalid source name")

        if not safe.endswith(".md"):
            safe = safe + ".md"

        # Try requested-language directory first, then the other one
        candidates = []
        kb_root = Path(settings.knowledge_dir)
        for candidate_lang in (lang, "ar" if lang == "en" else "en"):
            candidates.append(kb_root / candidate_lang / safe)

        for candidate in candidates:
            try:
                resolved = candidate.resolve()
                # Confirm we never escape kb_root
                kb_resolved = kb_root.resolve()
                if not str(resolved).startswith(str(kb_resolved)):
                    continue
                if resolved.is_file():
                    content = resolved.read_text(encoding="utf-8", errors="replace")
                    return {
                        "name":    safe,
                        "lang":    candidate.parent.name,
                        "content": content,
                    }
            except Exception as e:
                _logger.warning("source_read_failed", name=safe, error=str(e))
                continue

        raise HTTPException(status_code=404, detail=f"source not found: {safe}")

    return router

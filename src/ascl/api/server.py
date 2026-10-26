"""FastAPI app factory — patched to register the kiosk-supporting routes.

New routes added vs upstream:
  - POST /v1/voice           browser-mic STT → agent → TTS pipeline
  - GET  /v1/source/{name}   raw markdown of a KB source for the citation panel

The bare `/` now redirects to `/kiosk` so visitors who type the IP land
directly on the UI rather than the JSON service banner.
"""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from ..core.session import SessionStore
from ..llm.agent import AgentPipeline
from ..logging_setup import get_logger
from .routes_admin import make_admin_router
from .routes_chat import make_chat_router
from .routes_voice import make_voice_router
from .routes_health import make_health_router
from .routes_source import make_source_router

_logger = get_logger(__name__)


def create_app(
    agent: AgentPipeline,
    sessions: SessionStore,
    static_dir: str = "static/kiosk",
    stt=None,
    tts=None,
) -> FastAPI:
    app = FastAPI(
        title="ASCL AI Assistance Tool",
        version="1.0.0",
        docs_url="/docs",
        redoc_url=None,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Routers
    app.include_router(make_chat_router(agent, sessions))
    if stt is not None and tts is not None:
        app.include_router(
            make_voice_router(agent, stt, tts, sessions)
        )
        _logger.info("voice_route_mounted", path="/v1/voice")
    app.include_router(make_source_router())
    app.include_router(make_admin_router())
    app.include_router(make_health_router())

    # Kiosk static UI
    try:
        app.mount(
            "/kiosk",
            StaticFiles(directory=static_dir, html=True),
            name="kiosk",
        )
        _logger.info("kiosk_mounted", path="/kiosk", static_dir=static_dir)
    except Exception as e:
        _logger.warning(
            "kiosk_mount_failed",
            static_dir=static_dir,
            error=str(e),
        )

    # Land visitors on the kiosk UI directly
    @app.get("/", include_in_schema=False)
    async def root() -> RedirectResponse:
        return RedirectResponse(url="/kiosk/", status_code=302)

    @app.get("/info", include_in_schema=False)
    async def info() -> dict:
        return {
            "service": "ASCL AI Assistance Tool",
            "version": app.version,
            "docs":    "/docs",
            "kiosk":   "/kiosk",
            "health":  "/healthz",
        }

    return app

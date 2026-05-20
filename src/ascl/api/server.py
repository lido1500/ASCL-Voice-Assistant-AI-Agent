"""FastAPI app factory."""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from ..core.session import SessionStore
from ..llm.agent import AgentPipeline
from .routes_admin import make_admin_router
from .routes_chat import make_chat_router
from .routes_health import make_health_router


def create_app(
    agent: AgentPipeline,
    sessions: SessionStore,
    static_dir: str = "static/kiosk",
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

    app.include_router(make_chat_router(agent, sessions))
    app.include_router(make_admin_router())
    app.include_router(make_health_router())

    # Kiosk fallback UI
    try:
        app.mount(
            "/kiosk",
            StaticFiles(directory=static_dir, html=True),
            name="kiosk",
        )
    except Exception:
        # Static dir missing in some dev contexts --- not fatal.
        pass

    @app.get("/", include_in_schema=False)
    async def root() -> dict:
        return {
            "service": "ASCL AI Assistance Tool",
            "version": app.version,
            "docs": "/docs",
            "kiosk": "/kiosk",
            "health": "/healthz",
        }

    return app

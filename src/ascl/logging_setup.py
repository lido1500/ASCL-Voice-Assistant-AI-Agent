"""Structured JSON logging with request correlation.

CRITICAL FIX: `logging.basicConfig()` is a no-op if any imported library has
already installed a handler on the root logger (FastAPI, Pydantic, Uvicorn
all do this). That causes structlog messages to silently drop. We forcibly
reset handlers here so every INFO log actually reaches stdout.
"""
from __future__ import annotations

import logging
import sys

import structlog

from .settings import get_settings


_configured = False


def configure_logging() -> None:
    """Idempotent, force-resets root logger handlers so logs actually appear."""
    global _configured
    settings = get_settings()
    level = getattr(logging, settings.log_level.upper(), logging.INFO)

    root = logging.getLogger()
    # Remove ANY handlers already installed (uvicorn, fastapi, pydantic...).
    for h in list(root.handlers):
        root.removeHandler(h)

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(message)s"))
    root.addHandler(handler)
    root.setLevel(level)

    # Quiet chatty libraries so our logs are visible.
    for name in ("httpx", "httpcore", "uvicorn.access",
                 "chromadb", "sentence_transformers",
                 "urllib3", "faster_whisper"):
        logging.getLogger(name).setLevel(logging.WARNING)

    # Re-configure structlog every time --- safe due to the cache reset below.
    processors = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]
    if settings.env == "production":
        processors.append(structlog.processors.JSONRenderer())
    else:
        processors.append(structlog.dev.ConsoleRenderer())

    structlog.reset_defaults()  # clear any cached loggers from early imports
    structlog.configure(
        processors=processors,
        wrapper_class=structlog.make_filtering_bound_logger(level),
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=False,  # don't cache --- avoids stale config
    )
    _configured = True

    # Emit a synchronous print so the operator knows logging is live EVEN IF
    # structlog is somehow still broken in this environment.
    print(f"[logging] configured: level={settings.log_level} "
          f"env={settings.env} renderer="
          f"{'JSON' if settings.env == 'production' else 'Console'}",
          flush=True)


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    return structlog.get_logger(name)

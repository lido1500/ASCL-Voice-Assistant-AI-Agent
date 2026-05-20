"""Arabic diacritization (tashkeel) before Piper TTS.

Piper's ar_JO-kareem voice was trained on vocalized Arabic text. Without
this step, pronunciation is noticeably degraded. `mishkal` is pure Python
and works on ARM64 + Py3.8.

If `mishkal` is missing at import time, diacritize() returns input
unchanged and logs a one-time warning.
"""
from __future__ import annotations

from ..logging_setup import get_logger

_logger = get_logger(__name__)

try:  # pragma: no cover --- import-side effect
    from mishkal.tashkeel import TashkeelClass  # type: ignore
    _tashkeel = TashkeelClass()
    _AVAILABLE = True
    _logger.info("tashkeel_ready")
except Exception as _e:  # pragma: no cover
    _logger.warning("mishkal_unavailable", error=str(_e))
    _tashkeel = None
    _AVAILABLE = False


def is_available() -> bool:
    return _AVAILABLE


def diacritize(text: str) -> str:
    if not _AVAILABLE or not text.strip():
        return text
    try:
        return _tashkeel.tashkeel(text)
    except Exception as e:
        _logger.warning("tashkeel_failed", error=str(e))
        return text

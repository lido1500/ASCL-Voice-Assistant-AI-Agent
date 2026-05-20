"""Fast, deterministic language detection based on script + wordlist.

We do NOT rely on Whisper's language tag alone: it is noisy on short
utterances and wrong on code-switched input. This runs on text AFTER
transcription and is also used on LLM output before TTS.
"""
from __future__ import annotations

import re
from typing import Optional

from .types import Language


_ARABIC_RANGES = [
    (0x0600, 0x06FF),   # Arabic
    (0x0750, 0x077F),   # Arabic Supplement
    (0x08A0, 0x08FF),   # Arabic Extended-A
    (0xFB50, 0xFDFF),   # Arabic Presentation Forms-A
    (0xFE70, 0xFEFF),   # Arabic Presentation Forms-B
]

_LATIN_RE = re.compile(r"[A-Za-z]")


def _is_arabic_codepoint(cp: int) -> bool:
    for lo, hi in _ARABIC_RANGES:
        if lo <= cp <= hi:
            return True
    return False


def detect_language(text: str) -> Language:
    """Return Language based on the dominant script.

    Empty or script-free strings return Language.UNKNOWN.
    """
    if not text or not text.strip():
        return Language.UNKNOWN

    arabic = sum(1 for ch in text if _is_arabic_codepoint(ord(ch)))
    latin = len(_LATIN_RE.findall(text))

    if arabic == 0 and latin == 0:
        return Language.UNKNOWN
    if arabic >= 2 * max(latin, 1):
        return Language.AR
    if latin >= 2 * max(arabic, 1):
        return Language.EN
    # Ambiguous --- pick the larger, fall back to EN on exact tie.
    return Language.AR if arabic > latin else Language.EN


# ---------------------------------------------------------------------------
# Normalization helpers --- used for FAQ cache keys
# ---------------------------------------------------------------------------
_ARABIC_DIACRITICS_RE = re.compile(r"[\u064B-\u065F\u0670]")
_TATWEEL = "\u0640"


def normalize_arabic(text: str) -> str:
    """Strip diacritics, unify alef/yaa/taa-marbuta variants."""
    t = _ARABIC_DIACRITICS_RE.sub("", text)
    t = t.replace(_TATWEEL, "")
    t = t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    t = t.replace("ى", "ي")
    t = t.replace("ة", "ه")
    return t


def normalize_for_cache(text: str, language: Optional[Language] = None) -> str:
    t = text.strip().lower()
    lang = language or detect_language(t)
    if lang == Language.AR:
        t = normalize_arabic(t)
    t = re.sub(r"\s+", " ", t)
    return t

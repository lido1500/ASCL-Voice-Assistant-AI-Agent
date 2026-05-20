"""Language-aware text chunking.

Recursive splitter on paragraph / sentence / fallback-char boundaries.
Arabic and English use the same size targets; only the sentence regex
differs (Arabic uses ؟ as a question mark).
"""
from __future__ import annotations

import re
from typing import List

from ..core.types import Language


_PARA_RE = re.compile(r"\n\s*\n")
_SENT_RE = {
    Language.EN: re.compile(r"(?<=[.!?])\s+"),
    Language.AR: re.compile(r"(?<=[\.!\?؟])\s+"),
}


def _split_sentences(text: str, lang: Language) -> List[str]:
    regex = _SENT_RE.get(lang, _SENT_RE[Language.EN])
    return [s.strip() for s in regex.split(text) if s.strip()]


def chunk_text(
    text: str,
    lang: Language,
    target_chars: int = 900,
    overlap_chars: int = 120,
) -> List[str]:
    """Return a list of chunks <= target_chars with overlap_chars overlap."""
    chunks: List[str] = []
    paragraphs = [p.strip() for p in _PARA_RE.split(text) if p.strip()]

    buf = ""
    for para in paragraphs:
        if len(buf) + len(para) + 2 <= target_chars:
            buf = (buf + "\n\n" + para) if buf else para
            continue

        if buf:
            chunks.append(buf)
            buf = buf[-overlap_chars:] if overlap_chars else ""

        if len(para) <= target_chars:
            buf = (buf + "\n\n" + para) if buf else para
            continue

        sents = _split_sentences(para, lang)
        for sent in sents:
            if len(buf) + len(sent) + 1 <= target_chars:
                buf = (buf + " " + sent) if buf else sent
            else:
                if buf:
                    chunks.append(buf)
                    buf = buf[-overlap_chars:] if overlap_chars else ""
                if len(sent) > target_chars:
                    step = max(1, target_chars - overlap_chars)
                    for i in range(0, len(sent), step):
                        chunks.append(sent[i:i + target_chars])
                    buf = ""
                else:
                    buf = sent

    if buf:
        chunks.append(buf)
    return chunks

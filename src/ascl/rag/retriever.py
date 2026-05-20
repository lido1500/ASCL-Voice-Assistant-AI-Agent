"""Language-aware retriever with explicit confidence gating.

Design decisions (rationale):
  - English queries should see English chunks first, Arabic queries should
    see Arabic chunks first. Without this, cross-lingual retrieval pulls
    in the other language whenever its cosine scores happen to be higher,
    and the LLM then answers in that language --- confusing visitors.
  - We still allow a small number of cross-lingual chunks to pass, but
    only if they clear a high confidence bar (CROSS_LANG_MIN_SCORE).
    This handles the case where the target-language content genuinely
    does not exist in the KB and we would rather use the other-language
    content than refuse.
  - The grounding gate uses the TOP chunk's score: at least one strong
    match must exist. Supporting chunks can be weaker.
  - Returns ([], False) on ungrounded so the agent short-circuits to a
    localized refusal without wasting an LLM call.
"""
from __future__ import annotations

from typing import List, Tuple

from ..core.types import Language, RetrievedChunk
from ..logging_setup import get_logger
from ..settings import get_settings
from .embeddings import get_embedder
from .vectorstore import get_vectorstore

_logger = get_logger(__name__)

# How many same-language chunks to keep if available.
SAME_LANG_KEEP = 4
# How many cross-language chunks to keep as fallback supporting context.
CROSS_LANG_KEEP = 2
# Cross-language chunks must clear a higher bar to be included.
CROSS_LANG_MIN_SCORE = 0.55
# Oversample from Chroma so we have enough candidates to filter by language.
OVERSAMPLE_MULTIPLIER = 2


class Retriever:
    def __init__(self) -> None:
        s = get_settings()
        self.top_k = s.retriever_top_k
        self.min_score = s.retriever_min_score
        self.embedder = get_embedder()
        self.store = get_vectorstore()

    def _raw_to_chunks(self, raw: list) -> List[RetrievedChunk]:
        chunks: List[RetrievedChunk] = []
        for r in raw:
            meta = r.get("metadata") or {}
            lang_str = meta.get("language", "en")
            try:
                lang = Language(lang_str)
            except ValueError:
                lang = Language.UNKNOWN
            chunks.append(RetrievedChunk(
                text=r["document"],
                source=meta.get("source", "unknown"),
                language=lang,
                score=r["score"],
            ))
        return chunks

    def search(
        self,
        query: str,
        query_language: Language,
    ) -> Tuple[List[RetrievedChunk], bool]:
        # 1. Embed once.
        emb = self.embedder.encode([query])[0].tolist()

        # 2. Oversample: pull 2x top_k so we have enough candidates to
        #    re-rank by language preference.
        oversample = max(self.top_k * OVERSAMPLE_MULTIPLIER, 10)
        raw = self.store.query(emb, top_k=oversample)
        all_chunks = self._raw_to_chunks(raw)

        if not all_chunks:
            _logger.info(
                "retrieval_result",
                query_lang=query_language.value,
                n=0, top_score=0.0, grounded=False, reason="no_results",
            )
            return [], False

        # 3. Split by language.
        same_lang_chunks = [
            c for c in all_chunks if c.language == query_language
        ]
        cross_lang_chunks = [
            c for c in all_chunks if c.language != query_language
        ]

        # 4. Decide whether to use same-lang or fall back to cross-lang.
        #    Scenario A: same-lang has strong top match --> prefer same-lang.
        #    Scenario B: same-lang is weak but cross-lang is strong -->
        #                include cross-lang but keep its count low.
        #    Scenario C: both weak --> refuse.
        same_top = same_lang_chunks[0].score if same_lang_chunks else 0.0
        cross_top = cross_lang_chunks[0].score if cross_lang_chunks else 0.0

        selected: List[RetrievedChunk] = []
        reason = ""

        if same_top >= self.min_score:
            # Good same-language match. Use same-lang as primary.
            selected = same_lang_chunks[:SAME_LANG_KEEP]
            # Add a couple of high-confidence cross-lang for breadth.
            for c in cross_lang_chunks[:CROSS_LANG_KEEP]:
                if c.score >= CROSS_LANG_MIN_SCORE:
                    selected.append(c)
            reason = "same_lang_primary"
        elif cross_top >= CROSS_LANG_MIN_SCORE:
            # Fall back to cross-language content; information was not
            # written in the query language.
            selected = cross_lang_chunks[:SAME_LANG_KEEP]
            reason = "cross_lang_fallback"
        else:
            # Neither language cleared its bar.
            _logger.info(
                "retrieval_result",
                query_lang=query_language.value,
                n=len(all_chunks),
                top_score=round(max(same_top, cross_top), 3),
                same_top=round(same_top, 3),
                cross_top=round(cross_top, 3),
                grounded=False,
                reason="below_threshold",
            )
            return [], False

        top_score = selected[0].score if selected else 0.0
        n_same = sum(1 for c in selected if c.language == query_language)
        n_cross = len(selected) - n_same

        _logger.info(
            "retrieval_result",
            query_lang=query_language.value,
            n=len(selected),
            n_same_lang=n_same,
            n_cross_lang=n_cross,
            top_score=round(top_score, 3),
            same_top=round(same_top, 3),
            cross_top=round(cross_top, 3),
            grounded=True,
            reason=reason,
        )
        return selected, True

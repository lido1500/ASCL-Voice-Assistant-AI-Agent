"""Verify the agent refuses when retrieval confidence is below threshold.

Uses an in-process subclass of AgentPipeline that bypasses heavy init
(no embedder / chroma / ollama load), so the test is fully offline.
"""
from __future__ import annotations

from typing import List, Tuple
from unittest.mock import AsyncMock

import pytest


class _StubRetriever:
    def __init__(self) -> None:
        class _Store:
            def count(self_inner) -> int:
                return 0
        self.store = _Store()

    def search(self, query: str, query_language):
        # Always fail the confidence gate.
        return [], False


def _make_test_agent():
    """Build an AgentPipeline without loading the embedder / chroma / ollama."""
    from ascl.cache.faq_cache import FAQCache
    from ascl.llm.agent import AgentPipeline
    from ascl.settings import get_settings

    class _TestAgent(AgentPipeline):
        def __init__(self_inner):
            self_inner.settings = get_settings()
            self_inner.retriever = _StubRetriever()
            self_inner.llm = AsyncMock()
            self_inner.cache = FAQCache()

    return _TestAgent()


@pytest.mark.asyncio
async def test_agent_refuses_on_ungrounded_english_query():
    from ascl.core.types import Language, Session

    pipeline = _make_test_agent()
    session = Session()

    ans = await pipeline.answer(
        session, "What is quantum gravity?", Language.EN,
    )
    assert ans.grounded is False
    assert ans.language == Language.EN
    # Refusal must be in English
    assert (
        "knowledge base" in ans.text.lower()
        or "don't have" in ans.text.lower()
    )
    # LLM must NOT have been called
    pipeline.llm.chat.assert_not_awaited()


@pytest.mark.asyncio
async def test_agent_refuses_on_ungrounded_arabic_query():
    from ascl.core.types import Language, Session

    pipeline = _make_test_agent()
    session = Session()

    ans = await pipeline.answer(
        session, "ما هي نظرية كل شيء؟", Language.AR,
    )
    assert ans.grounded is False
    assert ans.language == Language.AR
    # Arabic refusal should mention "knowledge" or "information"
    assert "المعرفة" in ans.text or "معلومة" in ans.text
    pipeline.llm.chat.assert_not_awaited()


@pytest.mark.asyncio
async def test_agent_caches_successful_answer(monkeypatch):
    """When retrieval succeeds and the LLM returns an answer, the second
    call for the same question should be served from the FAQ cache."""
    from ascl.core.types import (AgentAnswer, Language, RetrievedChunk,
                                 Session)
    from ascl.llm.agent import AgentPipeline

    # Stub a retriever that succeeds
    class _OKRetriever:
        def __init__(self):
            class _S:
                def count(self_inner) -> int:
                    return 1
            self.store = _S()
        def search(self, q, lang):
            return (
                [RetrievedChunk(
                    text="The ASCL lab focuses on robotics and edge AI.",
                    source="en/lab.md",
                    language=Language.EN,
                    score=0.9,
                )],
                True,
            )

    from ascl.cache.faq_cache import FAQCache
    from ascl.settings import get_settings

    class _OKAgent(AgentPipeline):
        def __init__(self_inner):
            self_inner.settings = get_settings()
            self_inner.retriever = _OKRetriever()
            self_inner.llm = AsyncMock()
            self_inner.llm.chat.return_value = "The lab focuses on robotics."
            self_inner.cache = FAQCache()

    pipeline = _OKAgent()
    session = Session()

    a1 = await pipeline.answer(session, "What does ASCL focus on?", Language.EN)
    assert a1.grounded is True
    assert "robotics" in a1.text.lower()

    a2 = await pipeline.answer(session, "What does ASCL focus on?", Language.EN)
    assert a2.text == a1.text
    # LLM called exactly once (second turn served from cache)
    assert pipeline.llm.chat.await_count == 1

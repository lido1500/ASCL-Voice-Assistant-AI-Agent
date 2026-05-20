"""ASCL agent v4 - fixes the streaming empty-answer bug from v3.

Critical bug fix from Phase A measurement:
  v3's answer_stream() called `yield "", ans` after verifier rejection.
  The eval harness concatenated streamed deltas into the final answer,
  so empty deltas produced empty answers. The CSV showed `answer=""` for
  20/50 in-scope queries when the verifier was on.

Fix in v4:
  When the verifier rejects, yield the FULL refusal text as the final
  delta. The eval harness will then correctly capture the refusal text.

Other v4 changes:
  - Logs verifier decision_path (new field from verifier v2) for paper analysis
  - Adds verifier short-circuit awareness for the refusal case
"""
from __future__ import annotations

import os
import re
from typing import AsyncIterator, Dict, List, Optional, Tuple

from ..cache.faq_cache import FAQCache
from ..core.language import detect_language, normalize_for_cache
from ..core.prompt import REFUSAL, build_system_prompt
from ..core.types import AgentAnswer, Language, Message, Session
from ..exceptions import LLMError
from ..logging_setup import get_logger
from ..rag.privacy_classifier import (
    PRIVACY_REFUSAL, PrivacyTier, get_privacy_classifier,
)
from ..rag.retriever import Retriever
from ..settings import get_settings
from .ollama_client import OllamaClient, get_ollama_client
from .verifier import get_verifier

_logger = get_logger(__name__)


def _bool_env(name: str, default: bool) -> bool:
    v = os.environ.get(name, "").strip().lower()
    if v in ("1", "true", "yes", "on"):
        return True
    if v in ("0", "false", "no", "off"):
        return False
    return default


# Markdown stripper (carried over).
_RE_BOLD_ITALIC_STAR = re.compile(r"\*{1,3}([^*\n]+?)\*{1,3}")
_RE_BOLD_ITALIC_UNDERSCORE = re.compile(r"_{1,2}([^_\n]+?)_{1,2}")
_RE_HEADER = re.compile(r"^#{1,6}\s*", flags=re.MULTILINE)
_RE_BULLET = re.compile(r"^\s*[-*+]\s+", flags=re.MULTILINE)
_RE_NUMBERED = re.compile(r"^\s*\d+[.)]\s+", flags=re.MULTILINE)
_RE_NEWLINES = re.compile(r"\s*\n+\s*")
_RE_MULTISPACE = re.compile(r"\s{2,}")
_RE_MULTIPERIOD = re.compile(r"\.{2,}")
_RE_COLON_PERIOD = re.compile(r":\s*\.")
_RE_LAST_SENTENCE = re.compile(r"^(.*[.!?؟])", flags=re.DOTALL)
_TERMINAL_PUNCT = ".!?؟。"


def _strip_markdown(text: str) -> str:
    if not text:
        return text
    text = _RE_BOLD_ITALIC_STAR.sub(r"\1", text)
    text = _RE_BOLD_ITALIC_UNDERSCORE.sub(r"\1", text)
    text = _RE_HEADER.sub("", text)
    text = _RE_BULLET.sub("", text)
    text = _RE_NUMBERED.sub("", text)
    text = text.replace("`", "")
    text = _RE_NEWLINES.sub(". ", text)
    text = _RE_MULTISPACE.sub(" ", text)
    text = _RE_MULTIPERIOD.sub(".", text)
    text = _RE_COLON_PERIOD.sub(":", text)
    text = text.strip()
    if text and text[-1] not in _TERMINAL_PUNCT:
        m = _RE_LAST_SENTENCE.search(text)
        if m:
            cand = m.group(1).strip()
            if cand:
                text = cand
    return text


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------

class AgentPipeline:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.retriever = Retriever()
        self.llm: OllamaClient = get_ollama_client()
        import os as _os_cache
        _cache_disabled = _os_cache.getenv("ASCL_DISABLE_CACHE", "false").lower() in ("true", "1", "yes")
        if _cache_disabled:
            self.cache = FAQCache(max_size=0, ttl_seconds=0)
            _logger.info("cache_disabled_by_env")
        else:
            self.cache = FAQCache(max_size=256, ttl_seconds=3600)

        self.use_verifier: bool = _bool_env(
            "USE_VERIFIER",
            bool(getattr(self.settings, "verifier_enabled", True)),
        )
        self.use_privacy: bool = _bool_env(
            "USE_PRIVACY",
            bool(getattr(self.settings, "privacy_enabled", True)),
        )

        self.verifier = get_verifier()
        self.privacy = get_privacy_classifier()

        try:
            self.default_request_tier = PrivacyTier(
                os.environ.get("PRIVACY_DEFAULT_TIER",
                               getattr(self.settings, "privacy_default_tier",
                                       "public"))
            )
        except ValueError:
            self.default_request_tier = PrivacyTier.PUBLIC

        _logger.info(
            "agent_pipeline_initialized_v4",
            use_verifier=self.use_verifier,
            use_privacy=self.use_privacy,
            default_request_tier=self.default_request_tier.value,
        )

    def _resolve_language(
        self, session: Session, user_text: str, hint: Optional[Language],
    ) -> Language:
        lang = hint or detect_language(user_text)
        if lang == Language.UNKNOWN:
            lang = session.preferred_language or Language.EN
        session.preferred_language = lang
        return lang

    def _build_messages(
        self, system_prompt: str, history: List[Message], user_text: str,
    ) -> List[Dict]:
        msgs: List[Dict] = [{"role": "system", "content": system_prompt}]
        for m in history:
            if m.role in ("user", "assistant"):
                msgs.append({"role": m.role, "content": m.content})
        msgs.append({"role": "user", "content": user_text})
        return msgs

    def _record_turn(
        self, session: Session, user_text: str, answer_text: str,
        lang: Language,
    ) -> None:
        session.append(
            Message(role="user", content=user_text, language=lang),
            self.settings.session_history_turns,
        )
        session.append(
            Message(role="assistant", content=answer_text, language=lang),
            self.settings.session_history_turns,
        )

    def _build_metadata(
        self,
        privacy_intent: Optional[dict] = None,
        verifier_verdict: Optional[dict] = None,
        retrieval_reason: Optional[str] = None,
    ) -> Dict:
        md = {}
        if privacy_intent:
            md["privacy"] = privacy_intent
        if verifier_verdict:
            md["verifier"] = verifier_verdict
        if retrieval_reason:
            md["retrieval_reason"] = retrieval_reason
        return md

    def _attach_metadata(self, answer: AgentAnswer, md: Dict) -> AgentAnswer:
        if hasattr(answer, "metadata"):
            try:
                answer.metadata = md
            except Exception:
                pass
        return answer

    async def answer(
        self,
        session: Session,
        user_text: str,
        language_hint: Optional[Language] = None,
    ) -> AgentAnswer:
        lang = self._resolve_language(session, user_text, language_hint)
        privacy_md = None
        verifier_md = None

        # Privacy intent classification (early-exit on PRIVATE).
        if self.use_privacy:
            intent = self.privacy.classify_query_intent(user_text, lang)
            privacy_md = intent.to_dict()
            if intent.tier == PrivacyTier.PRIVATE:
                _logger.info(
                    "privacy_early_refusal",
                    lang=lang.value, pattern=intent.matched_pattern,
                )
                ans = AgentAnswer(
                    text=PRIVACY_REFUSAL[lang],
                    language=lang, sources=[], grounded=False,
                )
                return self._attach_metadata(
                    ans, self._build_metadata(privacy_intent=privacy_md),
                )

        # Cache.
        cache_key = normalize_for_cache(user_text, lang)
        cached = self.cache.get(cache_key)
        if cached is not None:
            _logger.info("cache_hit", session=session.id, lang=lang.value)
            ans = AgentAnswer(text=cached, language=lang, grounded=True)
            return self._attach_metadata(
                ans, self._build_metadata(privacy_intent=privacy_md),
            )

        # Retrieve.
        chunks, grounded = self.retriever.search(user_text, lang)

        # Privacy filter on retrieved chunks.
        if self.use_privacy and chunks:
            requested_tier = self.default_request_tier
            chunks = self.privacy.filter_chunks(chunks, requested_tier)
            if not chunks:
                grounded = False

        if not grounded:
            ans = AgentAnswer(
                text=REFUSAL[lang], language=lang, sources=[], grounded=False,
            )
            return self._attach_metadata(
                ans, self._build_metadata(
                    privacy_intent=privacy_md,
                    retrieval_reason="below_threshold_or_filtered",
                ),
            )

        # Generate.
        system_prompt = build_system_prompt(chunks, lang, grounded=True)
        window = self.settings.session_history_turns * 2
        messages = self._build_messages(
            system_prompt, session.history[-window:], user_text,
        )
        try:
            content = await self.llm.chat(messages)
        except LLMError as e:
            _logger.error("llm_failed", error=str(e))
            ans = AgentAnswer(
                text=REFUSAL[lang], language=lang, sources=[], grounded=False,
            )
            return self._attach_metadata(
                ans, self._build_metadata(privacy_intent=privacy_md),
            )

        clean_text = _strip_markdown(content.strip())

        # Verify grounding.
        if self.use_verifier and clean_text:
            verdict = await self.verifier.verify(
                user_text, chunks, clean_text, lang,
            )
            verifier_md = verdict.to_dict()
            if not verdict.entailed:
                _logger.warning(
                    "verifier_rejected",
                    confidence=verdict.confidence,
                    reason=verdict.reason[:80],
                    decision_path=verdict.decision_path,
                )
                ans = AgentAnswer(
                    text=REFUSAL[lang], language=lang,
                    sources=sorted({c.source for c in chunks}),
                    grounded=False,
                )
                return self._attach_metadata(
                    ans, self._build_metadata(
                        privacy_intent=privacy_md,
                        verifier_verdict=verifier_md,
                    ),
                )

        # Finalize.
        answer = AgentAnswer(
            text=clean_text, language=lang,
            sources=sorted({c.source for c in chunks}),
            grounded=True,
        )
        self.cache.put(cache_key, answer.text)
        self._record_turn(session, user_text, answer.text, lang)
        return self._attach_metadata(
            answer, self._build_metadata(
                privacy_intent=privacy_md,
                verifier_verdict=verifier_md,
            ),
        )

    async def answer_stream(
        self,
        session: Session,
        user_text: str,
        language_hint: Optional[Language] = None,
    ) -> AsyncIterator[Tuple[str, AgentAnswer]]:
        """Streaming variant.

        BUG FIX from v3: when verifier rejects, yield the FULL refusal text
        as the final delta. v3 yielded empty string, causing the eval harness
        (which concatenates deltas) to record empty answers.
        """
        lang = self._resolve_language(session, user_text, language_hint)

        if self.use_privacy:
            intent = self.privacy.classify_query_intent(user_text, lang)
            if intent.tier == PrivacyTier.PRIVATE:
                ans = AgentAnswer(
                    text=PRIVACY_REFUSAL[lang], language=lang, grounded=False,
                )
                yield ans.text, ans   # FIXED: emit refusal text as delta
                return

        cache_key = normalize_for_cache(user_text, lang)
        cached = self.cache.get(cache_key)
        if cached is not None:
            yield cached, AgentAnswer(text=cached, language=lang, grounded=True)
            return

        chunks, grounded = self.retriever.search(user_text, lang)
        if self.use_privacy and chunks:
            chunks = self.privacy.filter_chunks(chunks, self.default_request_tier)
            if not chunks:
                grounded = False

        if not grounded:
            ans = AgentAnswer(text=REFUSAL[lang], language=lang, grounded=False)
            yield ans.text, ans   # FIXED: emit refusal text as delta
            return

        system_prompt = build_system_prompt(chunks, lang, grounded=True)
        window = self.settings.session_history_turns * 2
        messages = self._build_messages(
            system_prompt, session.history[-window:], user_text,
        )

        buf: List[str] = []
        try:
            async for delta in self.llm.chat_stream(messages):
                buf.append(delta)
                yield delta, AgentAnswer(
                    text="".join(buf), language=lang, grounded=True,
                )
        except LLMError as e:
            _logger.error("llm_stream_failed", error=str(e))
            ans = AgentAnswer(text=REFUSAL[lang], language=lang, grounded=False)
            yield ans.text, ans   # FIXED: emit refusal text as delta
            return

        full = _strip_markdown("".join(buf).strip())

        # Verify on the full streamed answer.
        if self.use_verifier and full:
            verdict = await self.verifier.verify(user_text, chunks, full, lang)
            if not verdict.entailed:
                _logger.warning(
                    "verifier_rejected_stream",
                    confidence=verdict.confidence,
                    reason=verdict.reason[:80],
                    decision_path=verdict.decision_path,
                )
                ans = AgentAnswer(
                    text=REFUSAL[lang], language=lang,
                    sources=sorted({c.source for c in chunks}),
                    grounded=False,
                )
                # CRITICAL FIX from v3:
                # v3 was: yield "", ans  -- this produced empty answers
                # v4 is:  yield REFUSAL[lang], ans  -- emits the refusal text
                # so eval harness sees the actual refusal text in the final
                # delta and records it correctly in the CSV.
                yield REFUSAL[lang], ans
                return

        final = AgentAnswer(
            text=full, language=lang,
            sources=sorted({c.source for c in chunks}),
            grounded=True,
        )
        self.cache.put(cache_key, full)
        self._record_turn(session, user_text, full, lang)
        yield "", final

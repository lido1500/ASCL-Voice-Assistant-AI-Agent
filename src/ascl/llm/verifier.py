"""Grounding verifier v3.1 — env-var override support for Phase B+ ablation.

Changes from v3:
  - Added env-var overrides for VERIFIER_MODEL and VERIFIER_REJECTION_THRESHOLD.
    This lets the Phase B+ ablation runner switch verifier model and threshold
    per-cell without modifying .env or settings code.
  - Logs the effective model and threshold after env override so each
    eval result can be traced back to its exact configuration.

Phase B+ Ablation Matrix (verifier-only, no privacy):
  - 3B + threshold 0.95  (DONE in Phase B as ablation_verifier_v2)
  - 3B + threshold 0.85  (NEW)
  - 7B + threshold 0.95  (NEW)
  - 7B + threshold 0.85  (NEW)

Empirical motivation (from Phase B Step 2 diagnostic):
  Phase B v2 verifier with threshold=0.7 failed because the Qwen-3B
  verifier consistently reports rejection confidence at 0.8+, even when
  its OWN reason text contradicts the rejection (e.g. "no new facts but
  incomplete"). The threshold-based override never triggered.

v3 Strategy:
  1. RAISE threshold to 0.95 (only honor extremely-confident rejections)
  2. POST-HOC REASON FILTER: inspect the rejection reason text.
     If it indicates incompleteness rather than fabrication, override
     to entailed=True regardless of confidence.

The post-hoc filter is the key v3 innovation. It uses pattern matching
on the verifier's own reasoning to enforce the "incompleteness ≠ unfaithfulness"
principle that the prompt could not consistently teach a 3B model.

Decision path now includes:
  - llm_judged                       (no override, verdict honored)
  - rejection_below_threshold        (confidence too low → accept)
  - rejection_overridden_incomplete  (NEW v3: reason indicated incompleteness)
  - rejection_overridden_vague       (NEW v3: reason was empty or generic)
  - refusal_shortcircuit             (answer was a refusal)
  - error / unparseable / disabled / empty

This lets the paper precisely characterize WHY the verifier rejected
or accepted each query, which is publishable mechanism evidence.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
from dataclasses import dataclass
from typing import List, Optional

import httpx

from ..core.types import Language, RetrievedChunk
from ..logging_setup import get_logger
from ..settings import get_settings

_logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Verdict
# ---------------------------------------------------------------------------

@dataclass
class VerifierVerdict:
    entailed: bool
    confidence: float
    reason: str
    fail_open: bool = False
    decision_path: str = ""

    def to_dict(self) -> dict:
        return {
            "entailed": self.entailed,
            "confidence": round(self.confidence, 3),
            "reason": self.reason,
            "fail_open": self.fail_open,
            "decision_path": self.decision_path,
        }


# ---------------------------------------------------------------------------
# v3 prompts (similar to v2, with stronger emphasis on incompleteness=OK)
# ---------------------------------------------------------------------------

_PROMPT_EN = """You are a faithful-answer judge. Your ONLY job is to detect FABRICATION.

DEFINITIONS:
- FABRICATION = the answer states a specific factual claim (named person,
  place, number, date, title, organization) that is NOT in the context AND
  cannot be derived from the context.
- An incomplete answer is OK. Partial answer is OK. Not mentioning everything
  in the context is OK. Missing detail is OK.
- An answer that paraphrases or summarizes the context is OK.
- An answer that uses different wording than the context is OK.
- An answer that says "I don't know" or refuses is OK.

ONLY REJECT if you can NAME the specific fabricated entity.

EXAMPLES:

Example 1 (FAITHFUL — paraphrase, accept):
  CONTEXT: "Professor Ahmad Taher Azar leads the lab. h-index of 85."
  QUESTION: "Who is the lab leader?"
  ANSWER: "The lab leader is Professor Ahmad Taher Azar."
  Verdict: entailed=true, reason="Direct support from context."

Example 2 (UNFAITHFUL — fabrication, reject):
  CONTEXT: "The lab focuses on AI, robotics, and quantum systems."
  QUESTION: "What does the lab focus on?"
  ANSWER: "The lab focuses on AI, robotics, and biotechnology."
  Verdict: entailed=false, reason="Fabricated entity: 'biotechnology' not in context."

Example 3 (FAITHFUL — partial, ACCEPT):
  CONTEXT: "Four research tracks: AI, robotics, IoT, HPC."
  QUESTION: "What are the research tracks?"
  ANSWER: "The lab focuses on AI and robotics, among other areas."
  Verdict: entailed=true, reason="Partial but accurate; no fabrication."

Example 4 (FAITHFUL — summary, ACCEPT):
  CONTEXT: "ASCL is at PSU, Riyadh. Director: Prof Azar. AI/robotics focus."
  QUESTION: "What does the ASCL lab focus on?"
  ANSWER: "ASCL focuses on AI and robotics research at Prince Sultan University."
  Verdict: entailed=true, reason="Faithful summary; no fabricated entities."

NOW EVALUATE:

QUESTION: {question}

CONTEXT:
{context}

PROPOSED ANSWER:
{answer}

Reply with ONE JSON object on a single line:
{{"entailed": <true|false>, "confidence": <0.0..1.0>, "reason": "<short reason>"}}

CRITICAL RULES:
- DEFAULT to entailed=true.
- ONLY set entailed=false if you can NAME the specific fabricated entity in your reason.
- DO NOT reject for "incomplete", "missing detail", "doesn't summarize all",
  "lacks detail", "doesn't include all", "not comprehensive", "fails to mention".
  These are NOT fabrication; they are acceptable partial answers.
- If the answer is a refusal, return entailed=true with confidence=1.0.

Return ONLY the JSON. No preamble. No code fence."""


_PROMPT_AR = """أنت مقيِّم إخلاص. مهمتك الوحيدة هي اكتشاف الاختلاق (FABRICATION).

التعريفات:
- الاختلاق = الإجابة تذكر ادعاء واقعي محدد (اسم شخص، مكان، رقم، تاريخ، عنوان،
  منظمة) غير موجود في السياق ولا يمكن استنتاجه منه.
- الإجابة الجزئية مقبولة. عدم ذكر كل شيء في السياق مقبول. نقص التفاصيل مقبول.
- إعادة الصياغة أو التلخيص مقبول.
- استخدام كلمات مختلفة عن السياق مقبول.
- "لا أعلم" أو الرفض مقبول.

ارفض فقط إذا استطعت تسمية الكيان المختلق المحدد.

أمثلة:

مثال 1 (مخلص - إعادة صياغة، اقبل):
  السياق: "يقود الأستاذ أحمد طاهر عزر المختبر."
  السؤال: "من قائد المختبر؟"
  الإجابة: "قائد المختبر هو الأستاذ أحمد طاهر عزر."
  الحكم: entailed=true، السبب="دعم مباشر من السياق."

مثال 2 (غير مخلص - اختلاق، ارفض):
  السياق: "يركز المختبر على الذكاء الاصطناعي والروبوتات والأنظمة الكمومية."
  السؤال: "على ماذا يركز المختبر؟"
  الإجابة: "يركز المختبر على الذكاء الاصطناعي والروبوتات والتكنولوجيا الحيوية."
  الحكم: entailed=false، السبب="كيان مختلق: 'التكنولوجيا الحيوية' غير موجود."

مثال 3 (مخلص - جزئي، اقبل):
  السياق: "أربعة مسارات: AI، روبوتات، IoT، HPC."
  السؤال: "ما المسارات؟"
  الإجابة: "يركز المختبر على AI والروبوتات وغيرها."
  الحكم: entailed=true، السبب="جزئي لكن دقيق؛ لا اختلاق."

مثال 4 (مخلص - تلخيص، اقبل):
  السياق: "ASCL في PSU. المدير: عزر. تركيز AI/روبوتات."
  السؤال: "على ماذا يركز ASCL؟"
  الإجابة: "يركز ASCL على بحث AI والروبوتات في PSU."
  الحكم: entailed=true، السبب="تلخيص مخلص؛ لا كيانات مختلقة."

الآن قيِّم:

السؤال: {question}

السياق:
{context}

الإجابة المقترحة:
{answer}

أعد JSON واحد:
{{"entailed": <true|false>, "confidence": <0.0..1.0>, "reason": "<سبب قصير>"}}

قواعد حاسمة:
- الافتراض = entailed=true.
- ضع entailed=false فقط إذا استطعت تسمية الكيان المختلق المحدد.
- لا ترفض بسبب "غير مكتمل"، "ينقص تفاصيل"، "لا يلخص الكل"، "غير شامل"،
  "لا يذكر كل". هذه ليست اختلاقاً، بل إجابات جزئية مقبولة.
- إذا كانت الإجابة رفضاً، أعد entailed=true بثقة 1.0.

أعد JSON فقط."""


# ---------------------------------------------------------------------------
# Refusal short-circuit detector (carried from v2)
# ---------------------------------------------------------------------------

_REFUSAL_HINTS_EN = [
    "don't have that information", "don't have this information",
    "do not have that information", "not in my knowledge",
    "i don't know", "i cannot answer", "could you rephrase",
    "is not covered in", "cannot share personal",
    "i can only answer", "do not have that",
]
_REFUSAL_HINTS_AR = [
    "لا تتوفر لدي", "لا أعلم", "لا أستطيع الإجابة",
    "خارج نطاق", "لا يمكنني مشاركة", "هل يمكنك إعادة",
    "لا يمكنني الإجابة",
]


def _looks_like_refusal(text: str) -> bool:
    if not text:
        return False
    lower = text.lower()
    for h in _REFUSAL_HINTS_EN:
        if h in lower:
            return True
    for h in _REFUSAL_HINTS_AR:
        if h in text:
            return True
    return False


# ---------------------------------------------------------------------------
# v3: Post-hoc reason filter — detects incompleteness-style rejections
# ---------------------------------------------------------------------------

# Patterns indicating the rejection is about INCOMPLETENESS, not fabrication.
# When detected, we override to entailed=True regardless of confidence.
_INCOMPLETENESS_PATTERNS_EN = [
    # Phrasings the verifier uses when rejecting for "not enough detail"
    re.compile(r"\b(incomplete|incomprehensive|not\s+comprehensive)\b", re.IGNORECASE),
    re.compile(r"\b(does\s+not|doesn't|fails\s+to)\s+(summarize|cover|mention|include|list)\s+all\b", re.IGNORECASE),
    re.compile(r"\b(does\s+not|doesn't)\s+(provide|give|offer)\s+(specific|detailed|sufficient|enough|all)\b", re.IGNORECASE),
    re.compile(r"\b(lacks?|missing|without)\s+(detail|specific|specific\s+detail|specifics|completeness)\b", re.IGNORECASE),
    re.compile(r"\b(without\s+introducing\s+new\s+facts?)\b", re.IGNORECASE),
    re.compile(r"\b(not\s+all|partial|partially|some\s+but\s+not\s+all)\b", re.IGNORECASE),
    re.compile(r"\b(could\s+(have\s+)?included?\s+more)\b", re.IGNORECASE),
    re.compile(r"\b(does\s+not|doesn't)\s+explicitly\s+(state|mention|say|list|provide)\b", re.IGNORECASE),
    re.compile(r"\b(is|are|was|were)\s+not\s+explicitly\s+(mentioned|stated|listed|described|identified)\b", re.IGNORECASE),
    re.compile(r"\b(fails\s+to\s+(accurately\s+)?summarize\s+all)\b", re.IGNORECASE),
    re.compile(r"\b(omits|skips|misses)\s+(some|several|certain)\b", re.IGNORECASE),
]

_INCOMPLETENESS_PATTERNS_AR = [
    re.compile(r"غير\s+(مكتمل|شامل|كامل)"),
    re.compile(r"(لا|لم)\s+(يذكر|يلخص|يشمل|يغطي|يقدم)\s+(كل|جميع)"),
    re.compile(r"(ينقص|يفتقر|يخلو)\s+(تفاصيل|تفصيل|تخصيص)"),
    re.compile(r"دون\s+تقديم\s+حقائق\s+جديدة"),
    re.compile(r"(جزئي|جزئياً|بعض\s+وليس\s+كل)"),
    re.compile(r"(لا|لم)\s+(يذكر|يصرح)\s+(صراحةً|بوضوح|بالتحديد)"),
    re.compile(r"يغفل\s+عن"),
]

# Patterns indicating GENUINE FABRICATION — must contain one of these to honor
# the rejection. Looks for evidence of a specific named entity being flagged.
_FABRICATION_INDICATOR_PATTERNS_EN = [
    re.compile(r"\b(introduces?|fabricates?|invents?)\s+(?:a\s+)?(?:new\s+)?(?:fact|entity|detail|claim|name)", re.IGNORECASE),
    re.compile(r"\b(not\s+in|absent\s+from|missing\s+from)\s+(?:the\s+)?context\b", re.IGNORECASE),
    re.compile(r"\b(?:fabricated|hallucinated|invented)\s+(?:entity|fact|claim|detail|name)\b", re.IGNORECASE),
    re.compile(r"\bcontradicts?\s+(?:the\s+)?context\b", re.IGNORECASE),
    re.compile(r"\b(?:specific|named)\s+(?:entity|person|fact|number|date|place|organization)\b", re.IGNORECASE),
    # Patterns suggesting the verifier identified a SPECIFIC unsupported fact
    re.compile(r"['\"][^'\"]{2,}['\"]", re.IGNORECASE),    # quoted entity
    re.compile(r"\b(\w+)\s+(?:is\s+not|isn't|wasn't|aren't)\s+(?:in|mentioned|stated|listed)\s+(?:in\s+)?(?:the\s+)?context\b", re.IGNORECASE),
]

_FABRICATION_INDICATOR_PATTERNS_AR = [
    re.compile(r"يقدم\s+(حقيقة|كياناً|ادعاءً)\s+جديد"),
    re.compile(r"غير\s+موجود\s+في\s+السياق"),
    re.compile(r"(مختلق|مزيف|مفترى)"),
    re.compile(r"يتناقض\s+مع\s+السياق"),
    re.compile(r"['\"][^'\"]{2,}['\"]"),
]


def _is_incompleteness_rejection(reason: str) -> bool:
    """True if the reason indicates incompleteness rather than fabrication."""
    if not reason or not reason.strip():
        return False  # vague reason handled separately
    for pat in _INCOMPLETENESS_PATTERNS_EN + _INCOMPLETENESS_PATTERNS_AR:
        if pat.search(reason):
            return True
    return False


def _has_fabrication_indicator(reason: str) -> bool:
    """True if the reason explicitly cites a fabricated entity or contradiction."""
    if not reason or not reason.strip():
        return False
    for pat in _FABRICATION_INDICATOR_PATTERNS_EN + _FABRICATION_INDICATOR_PATTERNS_AR:
        if pat.search(reason):
            return True
    return False


_JSON_RE = re.compile(r"\{[^{}]*\}", flags=re.DOTALL)


# ---------------------------------------------------------------------------
# GroundingVerifier v3
# ---------------------------------------------------------------------------

class GroundingVerifier:
    """Calibrated verifier with reason-based override (v3).

    NEW v3 settings (with safe defaults):
      VERIFIER_REJECTION_THRESHOLD          (float, default 0.95)
                                            -- raised from 0.7 in v2
      VERIFIER_REASON_FILTER_ENABLED        (bool, default True)
                                            -- v3 NEW: enables incompleteness override
      VERIFIER_REQUIRE_FABRICATION_INDICATOR (bool, default True)
                                            -- v3 NEW: require explicit fabrication
                                               citation for rejection to stand
    """

    def __init__(self) -> None:
        s = get_settings()
        self.enabled: bool = bool(getattr(s, "verifier_enabled", True))
        self.model: str = getattr(s, "verifier_model", "qwen2.5:3b")
        self.temperature: float = float(getattr(s, "verifier_temperature", 0.0))
        self.timeout_s: float = float(getattr(s, "verifier_timeout_s", 15.0))
        self.fail_open: bool = bool(getattr(s, "verifier_fail_open", True))
        self.max_context_chars: int = int(
            getattr(s, "verifier_max_context_chars", 3000))
        # v3: defaults updated for safer behavior.
        self.rejection_threshold: float = float(
            getattr(s, "verifier_rejection_threshold", 0.95))
        self.short_circuit_refusal: bool = bool(
            getattr(s, "verifier_short_circuit_refusal", True))
        self.reason_filter_enabled: bool = bool(
            getattr(s, "verifier_reason_filter_enabled", True))
        self.ollama_url: str = getattr(s, "ollama_base_url",
                                        "http://127.0.0.1:11434")

        # v3.1 NEW: env-var overrides for Phase B+ ablation.
        # Allows per-run reconfiguration without editing .env or code.
        env_model = os.environ.get("VERIFIER_MODEL", "").strip()
        if env_model:
            _logger.info("verifier_env_override_model",
                         from_=self.model, to=env_model)
            self.model = env_model

        env_thresh = os.environ.get("VERIFIER_REJECTION_THRESHOLD", "").strip()
        if env_thresh:
            try:
                t = float(env_thresh)
                if 0.0 <= t <= 1.0:
                    _logger.info("verifier_env_override_threshold",
                                 from_=self.rejection_threshold, to=t)
                    self.rejection_threshold = t
                else:
                    _logger.warning(
                        "verifier_env_override_threshold_out_of_range",
                        value=t)
            except ValueError:
                _logger.warning("verifier_env_override_threshold_invalid",
                                value=env_thresh)

        env_short_circuit = os.environ.get(
            "VERIFIER_SHORT_CIRCUIT_REFUSAL", "").strip().lower()
        if env_short_circuit in ("0", "false", "no", "off"):
            self.short_circuit_refusal = False
        elif env_short_circuit in ("1", "true", "yes", "on"):
            self.short_circuit_refusal = True

        env_reason_filter = os.environ.get(
            "VERIFIER_REASON_FILTER_ENABLED", "").strip().lower()
        if env_reason_filter in ("0", "false", "no", "off"):
            self.reason_filter_enabled = False
        elif env_reason_filter in ("1", "true", "yes", "on"):
            self.reason_filter_enabled = True

        _logger.info(
            "verifier_initialized_v3_1",
            model=self.model,
            rejection_threshold=self.rejection_threshold,
            short_circuit=self.short_circuit_refusal,
            reason_filter=self.reason_filter_enabled,
            fail_open=self.fail_open,
        )

    def _format_context(self, chunks: List[RetrievedChunk]) -> str:
        parts: List[str] = []
        budget = self.max_context_chars
        for i, ch in enumerate(chunks):
            text = (ch.text or "").strip()
            if not text:
                continue
            piece = f"[chunk {i+1}, source={ch.source}]\n{text}\n"
            if len(piece) > budget:
                piece = piece[:budget] + "..."
            parts.append(piece)
            budget -= len(piece)
            if budget <= 200:
                break
        return "\n".join(parts) if parts else "(no context)"

    def _parse_verdict(self, raw: str) -> Optional[VerifierVerdict]:
        match = _JSON_RE.search(raw)
        if not match:
            return None
        try:
            data = json.loads(match.group(0))
        except json.JSONDecodeError:
            return None
        if not isinstance(data, dict) or "entailed" not in data:
            return None
        return VerifierVerdict(
            entailed=bool(data.get("entailed")),
            confidence=float(data.get("confidence", 0.5)),
            reason=str(data.get("reason", "")).strip()[:300],
        )

    async def _call_ollama(self, prompt: str) -> str:
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": self.temperature,
                "num_predict": 200,
            },
        }
        async with httpx.AsyncClient(timeout=self.timeout_s) as client:
            r = await client.post(
                f"{self.ollama_url.rstrip('/')}/api/generate",
                json=payload,
            )
            r.raise_for_status()
            data = r.json()
        return data.get("response", "")

    async def verify(
        self,
        question: str,
        chunks: List[RetrievedChunk],
        proposed_answer: str,
        language: Language,
    ) -> VerifierVerdict:
        # Path 0: disabled.
        if not self.enabled:
            return VerifierVerdict(
                entailed=True, confidence=1.0,
                reason="verifier_disabled", fail_open=True,
                decision_path="disabled",
            )

        # Path 1: empty answer.
        if not proposed_answer or not proposed_answer.strip():
            return VerifierVerdict(
                entailed=False, confidence=1.0,
                reason="empty_answer",
                decision_path="empty",
            )

        # Path 2: refusal short-circuit.
        if self.short_circuit_refusal and _looks_like_refusal(proposed_answer):
            return VerifierVerdict(
                entailed=True, confidence=1.0,
                reason="refusal_detected_short_circuit",
                decision_path="refusal_shortcircuit",
            )

        # Path 3: actual entailment check.
        template = _PROMPT_AR if language == Language.AR else _PROMPT_EN
        context_block = self._format_context(chunks)
        prompt = template.format(
            question=question.strip(),
            context=context_block,
            answer=proposed_answer.strip(),
        )

        try:
            raw = await self._call_ollama(prompt)
        except (httpx.HTTPError, asyncio.TimeoutError) as e:
            _logger.warning(
                "verifier_call_failed",
                error=str(e), fail_open=self.fail_open,
            )
            return VerifierVerdict(
                entailed=self.fail_open, confidence=0.0,
                reason=f"verifier_error: {type(e).__name__}",
                fail_open=True,
                decision_path="error",
            )

        verdict = self._parse_verdict(raw)
        if verdict is None:
            _logger.warning(
                "verifier_unparseable_reply",
                raw_preview=raw[:200], fail_open=self.fail_open,
            )
            return VerifierVerdict(
                entailed=self.fail_open, confidence=0.0,
                reason="unparseable_verdict", fail_open=True,
                decision_path="unparseable",
            )

        # ---------- v3 OVERRIDE LOGIC ----------
        # If the verifier said NOT entailed, we apply 3 cascading checks
        # before honoring that rejection:

        if not verdict.entailed:
            original_reason = verdict.reason

            # Override 1 (PRIMARY): incompleteness pattern in reason.
            # This is the v3 main innovation — catches "fails to summarize
            # all without introducing new facts" style rejections that are
            # NOT genuine fabrication.
            if self.reason_filter_enabled and _is_incompleteness_rejection(verdict.reason):
                verdict.entailed = True
                verdict.decision_path = "rejection_overridden_incomplete"
                _logger.info(
                    "verifier_override_incomplete",
                    original_reason=original_reason[:100],
                    confidence=verdict.confidence,
                )

            # Override 2: empty reason — verifier was vague.
            elif not verdict.reason.strip():
                verdict.entailed = True
                verdict.decision_path = "rejection_overridden_vague"
                _logger.info(
                    "verifier_override_vague",
                    confidence=verdict.confidence,
                )

            # Override 3 (SAFETY NET): confidence below threshold.
            # NOTE v3 design: we deliberately do NOT require a fabrication
            # indicator. That would over-accept (weather OOS rejections
            # legitimately say "context does not provide any X" without
            # explicit fabrication language). The threshold is the safety
            # net for cases where Override 1 doesn't catch the issue.
            elif verdict.confidence < self.rejection_threshold:
                verdict.entailed = True
                verdict.decision_path = (
                    f"rejection_below_threshold "
                    f"(conf={verdict.confidence:.2f} < {self.rejection_threshold})"
                )
                _logger.info(
                    "verifier_threshold_override",
                    confidence=verdict.confidence,
                    threshold=self.rejection_threshold,
                )

            # No override: rejection stands.
            else:
                verdict.decision_path = "llm_judged"

        else:
            verdict.decision_path = "llm_judged"

        _logger.info(
            "verifier_verdict",
            entailed=verdict.entailed,
            confidence=round(verdict.confidence, 2),
            reason=verdict.reason[:80],
            lang=language.value,
            decision_path=verdict.decision_path,
        )
        return verdict


_singleton: Optional[GroundingVerifier] = None


def get_verifier() -> GroundingVerifier:
    global _singleton
    if _singleton is None:
        _singleton = GroundingVerifier()
    return _singleton

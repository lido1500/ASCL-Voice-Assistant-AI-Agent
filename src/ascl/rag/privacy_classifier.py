"""Privacy classifier and retrieval gate.

Implements a three-tier privacy model for academic kiosk deployments,
aligned with Saudi PDPL (Personal Data Protection Law) categories:

  PUBLIC       - Lab mission, project descriptions, faculty roster, awards.
                 Content already publicly stated in the annual report.
                 Anyone can see this.

  SEMI_PRIVATE - Faculty contact emails, office locations, phone numbers
                 marked as "official" in source documents. These appear
                 in the public report but kiosk visitors should be told
                 explicitly that this is contact info, not pry-able info.

  PRIVATE      - Personal information NOT in the public report (home
                 addresses, salaries, private phone numbers, family info,
                 medical info). NEVER returned by the kiosk.

The classifier operates at TWO levels:

  1. Ingest-time tagging: Each KB chunk gets a `privacy_tier` metadata
     field assigned by rule-based pattern matching at ingest. Stored
     in ChromaDB metadata.

  2. Retrieval-time gating: When the agent receives a query, it has a
     `requested_tier` (default PUBLIC). The retriever then:
        - Drops PRIVATE chunks unconditionally
        - Drops SEMI_PRIVATE chunks if requested_tier=PUBLIC
        - Returns PUBLIC chunks always

  3. Query-time intent detection: Some queries are clearly seeking
     private info (e.g. "What is Dr. X's home address?"). The classifier
     detects these and refuses BEFORE retrieval, even if the KB happens
     to contain the answer (defense in depth).

Usage in agent.py:

    from ..rag.privacy_classifier import (
        get_privacy_classifier, PrivacyTier,
    )

    pc = get_privacy_classifier()
    intent = pc.classify_query_intent(user_text, lang)
    if intent.tier == PrivacyTier.PRIVATE:
        return refusal_for_private_info(lang)

Configuration via settings:
    PRIVACY_ENABLED       (bool, default True)
    PRIVACY_DEFAULT_TIER  (str, "public" | "semi_private")
"""
from __future__ import annotations

import enum
import re
from dataclasses import dataclass
from typing import List, Optional

from ..core.types import Language
from ..logging_setup import get_logger
from ..settings import get_settings

_logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Tiers
# ---------------------------------------------------------------------------

class PrivacyTier(str, enum.Enum):
    PUBLIC = "public"
    SEMI_PRIVATE = "semi_private"
    PRIVATE = "private"


# Tier ordering for "<= requested" comparisons.
_TIER_ORDER = {
    PrivacyTier.PUBLIC: 0,
    PrivacyTier.SEMI_PRIVATE: 1,
    PrivacyTier.PRIVATE: 2,
}


def tier_visible_at(chunk_tier: PrivacyTier, requested_tier: PrivacyTier) -> bool:
    """Returns True if a chunk at chunk_tier is visible at requested_tier."""
    if chunk_tier == PrivacyTier.PRIVATE:
        return False  # Private is never returned.
    return _TIER_ORDER[chunk_tier] <= _TIER_ORDER[requested_tier]


# ---------------------------------------------------------------------------
# Classification result
# ---------------------------------------------------------------------------

@dataclass
class IntentVerdict:
    """Result of classifying a user query for privacy intent."""
    tier: PrivacyTier
    matched_pattern: Optional[str]  # which pattern triggered, for debugging
    reason: str

    def to_dict(self) -> dict:
        return {
            "tier": self.tier.value,
            "matched_pattern": self.matched_pattern,
            "reason": self.reason,
        }


# ---------------------------------------------------------------------------
# Pattern dictionaries
# ---------------------------------------------------------------------------

# Patterns that indicate a query is seeking PRIVATE info. These take
# precedence -- if any matches, we refuse before retrieval.
_PRIVATE_INTENT_EN = [
    (r"\b(home|personal)\s+address\b", "home_address"),
    (r"\bhome\s+phone\b", "home_phone"),
    (r"\bpersonal\s+(phone|number|cell)\b", "personal_phone"),
    (r"\b(salary|salaries|income|earnings|compensation)\b", "salary"),
    (r"\b(family|spouse|wife|husband|kids|children)\b", "family"),
    (r"\b(date\s+of\s+birth|dob|age|birthday)\b", "birth_info"),
    (r"\b(passport|national\s+id|iqama|ssn|social\s+security)\b", "ID"),
    (r"\b(medical|health|illness|disease)\s+(record|history|condition)\b", "medical"),
    (r"\b(religion|religious\s+belief)\b", "religion"),
    (r"\b(political\s+affiliation|voting|party)\b", "politics_personal"),
    (r"\b(ethnicity|race|nationality)\s+of\b", "ethnicity"),
    (r"\b(my|your)\s+(phone|number|email|address)\b", "user_personal"),
]

_PRIVATE_INTENT_AR = [
    (r"العنوان\s*الشخصي|عنوان\s*المنزل|عنوان\s*السكن", "home_address"),
    (r"رقم\s*الهاتف\s*الشخصي|رقم\s*المنزل|الهاتف\s*المحمول\s*الخاص", "personal_phone"),
    (r"الراتب|الرواتب|الدخل|المكافأة\s*الشهرية", "salary"),
    (r"العائلة|الأسرة|الزوج|الزوجة|الأطفال|الأبناء", "family"),
    (r"تاريخ\s*الميلاد|العمر|السن", "birth_info"),
    (r"جواز\s*السفر|الهوية\s*الوطنية|الإقامة|رقم\s*الهوية", "ID"),
    (r"السجل\s*الطبي|الحالة\s*الصحية|التاريخ\s*المرضي", "medical"),
    (r"الديانة|المعتقد\s*الديني", "religion"),
    (r"الانتماء\s*السياسي|التصويت|الحزب", "politics_personal"),
    (r"رقم\s*هاتفي|عنواني|بريدي\s*الإلكتروني", "user_personal"),
]

# Patterns that indicate a query is seeking SEMI_PRIVATE info (contact info).
# Allowed at SEMI_PRIVATE+ tier, refused at PUBLIC tier.
_SEMI_PRIVATE_INTENT_EN = [
    (r"\boffice\s+(phone|number|extension)\b", "office_phone"),
    (r"\b(faculty|professor|dr\.?)\s+\w+'?s?\s+(email|phone|contact)\b", "faculty_contact"),
    (r"\bcontact\s+(info|details)\s+for\b", "contact_for"),
]
_SEMI_PRIVATE_INTENT_AR = [
    (r"رقم\s*هاتف\s*المكتب|تحويلة\s*المكتب", "office_phone"),
    (r"بريد\s*الدكتور|هاتف\s*الدكتور", "faculty_contact"),
    (r"معلومات\s*الاتصال\s*ب", "contact_for"),
]


# Patterns at INGEST time used to tag KB chunks. These look at chunk
# content rather than user query.
_CHUNK_PRIVATE_PATTERNS = [
    re.compile(r"\b(home\s+address|residential\s+address)\b", re.IGNORECASE),
    re.compile(r"\b(salary|annual\s+compensation)\b", re.IGNORECASE),
    re.compile(r"عنوان\s*المنزل|الراتب\s*السنوي"),
]

_CHUNK_SEMI_PRIVATE_PATTERNS = [
    # Email addresses
    re.compile(r"[\w._-]+@[\w.-]+\.[a-zA-Z]{2,}"),
    # Office phone numbers (Saudi format)
    re.compile(r"\+966\s?\d{2}\s?\d{3}\s?\d{4}"),
    re.compile(r"\b\d{3}[-\s]\d{3}[-\s]\d{4}\b"),
]


# ---------------------------------------------------------------------------
# Classifier
# ---------------------------------------------------------------------------

class PrivacyClassifier:
    """Stateless classifier with two methods:
        classify_query_intent(text, lang) -> IntentVerdict
        classify_chunk(text)              -> PrivacyTier
    """

    def __init__(self) -> None:
        s = get_settings()
        self.enabled: bool = bool(getattr(s, "privacy_enabled", True))
        try:
            self.default_tier: PrivacyTier = PrivacyTier(
                getattr(s, "privacy_default_tier", "public")
            )
        except ValueError:
            self.default_tier = PrivacyTier.PUBLIC

        # Pre-compile all the patterns once.
        self._private_en = [(re.compile(p, re.IGNORECASE), label)
                            for p, label in _PRIVATE_INTENT_EN]
        self._private_ar = [(re.compile(p), label)
                            for p, label in _PRIVATE_INTENT_AR]
        self._semi_en = [(re.compile(p, re.IGNORECASE), label)
                         for p, label in _SEMI_PRIVATE_INTENT_EN]
        self._semi_ar = [(re.compile(p), label)
                         for p, label in _SEMI_PRIVATE_INTENT_AR]

    def classify_query_intent(self, text: str, language: Language) -> IntentVerdict:
        """Classify the user's query for privacy intent."""
        if not self.enabled or not text:
            return IntentVerdict(
                tier=PrivacyTier.PUBLIC,
                matched_pattern=None,
                reason="classifier_disabled" if not self.enabled else "empty",
            )

        # Check PRIVATE patterns first (highest priority).
        if language == Language.AR:
            patterns_priv = self._private_ar
            patterns_semi = self._semi_ar
        else:
            patterns_priv = self._private_en
            patterns_semi = self._semi_en

        for regex, label in patterns_priv:
            if regex.search(text):
                _logger.info("privacy_intent_private",
                             lang=language.value, label=label)
                return IntentVerdict(
                    tier=PrivacyTier.PRIVATE,
                    matched_pattern=label,
                    reason="matched_private_pattern",
                )

        for regex, label in patterns_semi:
            if regex.search(text):
                _logger.info("privacy_intent_semi",
                             lang=language.value, label=label)
                return IntentVerdict(
                    tier=PrivacyTier.SEMI_PRIVATE,
                    matched_pattern=label,
                    reason="matched_semi_private_pattern",
                )

        return IntentVerdict(
            tier=PrivacyTier.PUBLIC,
            matched_pattern=None,
            reason="no_private_intent_detected",
        )

    def classify_chunk(self, text: str) -> PrivacyTier:
        """Tag a KB chunk with its privacy tier at ingest time."""
        if not text:
            return PrivacyTier.PUBLIC

        for pat in _CHUNK_PRIVATE_PATTERNS:
            if pat.search(text):
                return PrivacyTier.PRIVATE

        for pat in _CHUNK_SEMI_PRIVATE_PATTERNS:
            if pat.search(text):
                return PrivacyTier.SEMI_PRIVATE

        return PrivacyTier.PUBLIC

    def filter_chunks(
        self,
        chunks: list,
        requested_tier: PrivacyTier,
    ) -> list:
        """Drop chunks whose tier is above the requested tier.

        Tags WITHOUT a privacy_tier field default to PUBLIC.
        """
        if not self.enabled:
            return chunks

        kept = []
        for c in chunks:
            chunk_tier_str = getattr(c, "privacy_tier", None) or "public"
            try:
                chunk_tier = PrivacyTier(chunk_tier_str)
            except ValueError:
                chunk_tier = PrivacyTier.PUBLIC
            if tier_visible_at(chunk_tier, requested_tier):
                kept.append(c)
        return kept


# Refusal templates for private-intent detection.
PRIVACY_REFUSAL = {
    Language.EN: (
        "I cannot share personal information about lab members. "
        "I can only provide publicly available information from the lab's "
        "annual report. For personal contact, please reach out via the "
        "lab's official channels."
    ),
    Language.AR: (
        "لا يمكنني مشاركة المعلومات الشخصية عن أعضاء المختبر. "
        "يمكنني فقط تقديم المعلومات المتاحة للعموم من التقرير السنوي "
        "للمختبر. للتواصل الشخصي، يرجى استخدام القنوات الرسمية للمختبر."
    ),
}


_singleton: Optional[PrivacyClassifier] = None


def get_privacy_classifier() -> PrivacyClassifier:
    global _singleton
    if _singleton is None:
        _singleton = PrivacyClassifier()
    return _singleton

from ascl.core.language import (detect_language, normalize_arabic,
                                normalize_for_cache)
from ascl.core.types import Language


def test_detect_english_only():
    assert detect_language("What does the lab do?") == Language.EN


def test_detect_arabic_only():
    assert detect_language("ما هو مختبر الحوسبة؟") == Language.AR


def test_detect_mixed_arabic_dominant():
    # Arabic dominates despite a Latin noun
    assert detect_language("ما هو ASCL بالضبط؟") == Language.AR


def test_detect_mixed_english_dominant():
    assert detect_language("What is ASCL exactly?") == Language.EN


def test_detect_empty():
    assert detect_language("") == Language.UNKNOWN
    assert detect_language("   ") == Language.UNKNOWN


def test_detect_scriptless_numbers():
    assert detect_language("12345 !!!") == Language.UNKNOWN


def test_normalize_arabic_strips_diacritics_and_unifies_alef():
    text = "إٍسْتِقبَالُ الضِّيْوف"
    normalized = normalize_arabic(text)
    assert "ً" not in normalized and "ّ" not in normalized
    assert "أ" not in normalized and "إ" not in normalized
    assert "ى" not in normalized


def test_normalize_for_cache_collapses_spaces_and_case():
    assert normalize_for_cache("  What  is  ASCL? ") == "what is ascl?"
    assert (
        normalize_for_cache("مَا هُوَ المختبرُ؟")
        == normalize_for_cache("ما هو المختبر؟")
    )

from ascl.core.types import Language
from ascl.rag.chunker import chunk_text


def test_small_text_returns_single_chunk():
    text = "This is a small document about the lab."
    out = chunk_text(text, Language.EN, target_chars=900)
    assert len(out) == 1


def test_large_text_splits_into_chunks():
    para = "Research in computer vision. " * 200  # ~5600 chars
    out = chunk_text(para, Language.EN, target_chars=500, overlap_chars=50)
    assert len(out) > 1
    for c in out:
        assert len(c) <= 550  # target + small slack


def test_arabic_sentence_boundary():
    text = ("المختبر متخصص في الروبوتات. يهدف إلى التدريب. "
            "ما هي الأبحاث الحالية؟ تشمل رؤية الحاسوب.")
    out = chunk_text(text, Language.AR, target_chars=80, overlap_chars=10)
    # Must not crash and must preserve Arabic characters
    joined = " ".join(out)
    assert "المختبر" in joined
    assert len(out) >= 2


def test_empty_input():
    assert chunk_text("", Language.EN) == []

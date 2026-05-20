"""Integration test: confirm that retrieval returns relevant chunks for
seed bilingual questions. Requires the CPU embedding model to be
downloadable --- skip if not.

Mark: integration. Run only when you've pre-cached the embedding model.
"""
from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_INTEGRATION") != "1",
    reason="set RUN_INTEGRATION=1 to enable integration tests",
)


@pytest.fixture(scope="module")
def tmp_knowledge_root():
    root = Path(tempfile.mkdtemp(prefix="ascl_kb_"))
    (root / "en").mkdir()
    (root / "ar").mkdir()
    (root / "en" / "lab.md").write_text(
        "# ASCL\n\nThe Automated Systems and Computing Lab focuses on "
        "robotics, edge AI, and computer vision at Prince Sultan University.\n",
        encoding="utf-8",
    )
    (root / "ar" / "lab.md").write_text(
        "# المختبر\n\nمختبر الأنظمة الآلية والحوسبة يركز على الروبوتات "
        "والذكاء الاصطناعي على الحافة ورؤية الحاسوب.\n",
        encoding="utf-8",
    )
    yield root
    shutil.rmtree(root, ignore_errors=True)


def test_retriever_bilingual(tmp_knowledge_root, monkeypatch):
    chroma_dir = Path(tempfile.mkdtemp(prefix="ascl_chroma_"))
    monkeypatch.setenv("CHROMA_PATH", str(chroma_dir))
    monkeypatch.setenv("KNOWLEDGE_DIR", str(tmp_knowledge_root))
    monkeypatch.setenv("CHROMA_COLLECTION", "ascl_test")
    monkeypatch.setenv("EMBEDDING_DEVICE", "cpu")

    # Force settings reload
    from ascl.settings import get_settings
    get_settings.cache_clear()

    from ascl.core.types import Language
    from ascl.rag.ingest import ingest_directory
    from ascl.rag.retriever import Retriever

    # Reset module-level singletons
    import ascl.rag.vectorstore as vs
    import ascl.rag.embeddings as em
    vs._instance = None
    em._instance = None

    totals = ingest_directory(clear_first=True)
    assert totals["chunks"] > 0

    r = Retriever()
    en_chunks, grounded_en = r.search("What does the lab focus on?",
                                      Language.EN)
    assert grounded_en is True
    assert any("robotics" in c.text.lower() for c in en_chunks)

    ar_chunks, grounded_ar = r.search("على ماذا يركز المختبر؟", Language.AR)
    assert grounded_ar is True
    assert any("الروبوتات" in c.text for c in ar_chunks)

    shutil.rmtree(chroma_dir, ignore_errors=True)

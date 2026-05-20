"""Ingest markdown / txt files into Chroma.

Layout expected:
    {KNOWLEDGE_DIR}/en/*.md   -> lang=en
    {KNOWLEDGE_DIR}/ar/*.md   -> lang=ar
Any file under en/ or ar/ (recursive) is picked up.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Dict, List

from ..core.types import Language
from ..logging_setup import get_logger
from ..settings import get_settings
from .chunker import chunk_text
from .embeddings import get_embedder
from .vectorstore import get_vectorstore

_logger = get_logger(__name__)


def _iter_files(base: Path, lang: Language) -> List[Path]:
    sub = base / lang.value
    if not sub.exists():
        return []
    return sorted([
        p for p in sub.rglob("*")
        if p.suffix.lower() in {".md", ".txt"} and p.is_file()
    ])


def _doc_id(source: str, lang: str, idx: int, text: str) -> str:
    h = hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]
    return f"{lang}:{source}:{idx}:{h}"


def ingest_directory(clear_first: bool = False) -> Dict[str, int]:
    s = get_settings()
    base = s.knowledge_dir
    if not base.exists():
        raise FileNotFoundError(f"Knowledge directory not found: {base}")

    store = get_vectorstore()
    if clear_first:
        _logger.warning("clearing_collection", collection=s.chroma_collection)
        store.reset_collection()

    embedder = get_embedder()

    totals = {"files": 0, "chunks": 0}
    for lang in (Language.EN, Language.AR):
        files = _iter_files(base, lang)
        for f in files:
            text = f.read_text(encoding="utf-8").strip()
            if not text:
                continue
            chunks = chunk_text(text, lang)
            if not chunks:
                continue

            ids: List[str] = []
            docs: List[str] = []
            metas: List[Dict] = []
            rel = str(f.relative_to(base))
            for i, c in enumerate(chunks):
                ids.append(_doc_id(rel, lang.value, i, c))
                docs.append(c)
                metas.append({
                    "source": rel,
                    "language": lang.value,
                    "chunk_index": i,
                })

            embeddings = embedder.encode(docs).tolist()
            store.upsert(ids=ids, embeddings=embeddings,
                         documents=docs, metadatas=metas)
            totals["files"] += 1
            totals["chunks"] += len(chunks)
            _logger.info("ingested_file", file=rel, lang=lang.value,
                         chunks=len(chunks))

    _logger.info("ingest_complete", **totals, total_in_db=store.count())
    return totals


def _main() -> None:
    import argparse
    from ..logging_setup import configure_logging
    configure_logging()
    ap = argparse.ArgumentParser(description="Ingest knowledge base into Chroma")
    ap.add_argument("--clear", action="store_true",
                    help="Clear collection before ingest")
    args = ap.parse_args()
    totals = ingest_directory(clear_first=args.clear)
    print(totals)


if __name__ == "__main__":
    _main()

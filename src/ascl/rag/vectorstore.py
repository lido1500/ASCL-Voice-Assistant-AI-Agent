"""Thin, explicit Chroma wrapper. No LangChain.

Telemetry is disabled because Chroma pulls posthog, which in 4.x requires
Python 3.9+. We pin chromadb to 0.4.24 in requirements.txt to keep this
working on Python 3.8.
"""
from __future__ import annotations

import os
from typing import Dict, List, Optional

import chromadb
from chromadb.config import Settings as ChromaSettings

from ..exceptions import RetrievalError
from ..logging_setup import get_logger
from ..settings import get_settings

_logger = get_logger(__name__)


class VectorStore:
    def __init__(self, path: str, collection: str) -> None:
        os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")
        try:
            self._client = chromadb.PersistentClient(
                path=path,
                settings=ChromaSettings(
                    anonymized_telemetry=False,
                    allow_reset=True,
                ),
            )
        except Exception as e:
            raise RetrievalError(f"chroma_open_failed: {e}") from e

        self._col = self._client.get_or_create_collection(
            name=collection,
            metadata={"hnsw:space": "cosine"},
        )
        _logger.info("chroma_opened", path=path, collection=collection,
                     count=self._col.count())

    def upsert(
        self,
        ids: List[str],
        embeddings: List[List[float]],
        documents: List[str],
        metadatas: List[Dict],
    ) -> None:
        if not ids:
            return
        self._col.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas,
        )

    def query(
        self,
        embedding: List[float],
        top_k: int = 6,
        where: Optional[Dict] = None,
    ) -> List[Dict]:
        try:
            res = self._col.query(
                query_embeddings=[embedding],
                n_results=top_k,
                where=where,
            )
        except Exception as e:
            raise RetrievalError(f"chroma_query_failed: {e}") from e

        out: List[Dict] = []
        ids = (res.get("ids") or [[]])[0]
        docs = (res.get("documents") or [[]])[0]
        metas = (res.get("metadatas") or [[]])[0]
        dists = (res.get("distances") or [[]])[0]
        for i, d, m, dist in zip(ids, docs, metas, dists):
            # Cosine distance in Chroma = 1 - cosine_similarity.
            score = max(0.0, 1.0 - float(dist))
            out.append({
                "id": i,
                "document": d,
                "metadata": m or {},
                "score": score,
            })
        return out

    def count(self) -> int:
        return self._col.count()

    def reset_collection(self) -> None:
        name = self._col.name
        self._client.delete_collection(name)
        self._col = self._client.get_or_create_collection(
            name=name,
            metadata={"hnsw:space": "cosine"},
        )


_instance: Optional[VectorStore] = None


def get_vectorstore() -> VectorStore:
    global _instance
    if _instance is None:
        s = get_settings()
        s.chroma_path.mkdir(parents=True, exist_ok=True)
        _instance = VectorStore(str(s.chroma_path), s.chroma_collection)
    return _instance

"""Shared embedding model. bge-m3 on GPU. Singleton --- loading is expensive.

bge-m3 is multilingual (Arabic + English) with a 1024-dim output and
excellent retrieval quality at this size. On Jetson Orin it loads in ~7 s
and produces embeddings at ~200 sentences/sec on GPU.
"""
from __future__ import annotations

from typing import List, Optional

import numpy as np
from sentence_transformers import SentenceTransformer

from ..exceptions import RetrievalError
from ..logging_setup import get_logger
from ..settings import get_settings

_logger = get_logger(__name__)

_instance: Optional["Embedder"] = None


class Embedder:
    def __init__(self, model_name: str, device: str) -> None:
        _logger.info("loading_embedding_model", model=model_name, device=device)
        try:
            self.model = SentenceTransformer(model_name, device=device)
        except Exception as e:
            # Retry once on CPU if CUDA fails (e.g., wrong driver).
            _logger.warning("embedder_cuda_failed_trying_cpu", error=str(e))
            self.model = SentenceTransformer(model_name, device="cpu")
        self.dim = self.model.get_sentence_embedding_dimension()
        _logger.info("embedding_model_loaded", dim=self.dim)

    def encode(self, texts: List[str], batch_size: int = 32) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        try:
            return self.model.encode(
                texts,
                batch_size=batch_size,
                normalize_embeddings=True,
                show_progress_bar=False,
                convert_to_numpy=True,
            )
        except Exception as e:
            raise RetrievalError(f"embedding failed: {e}") from e


def get_embedder() -> Embedder:
    global _instance
    if _instance is None:
        s = get_settings()
        _instance = Embedder(s.embedding_model, s.embedding_device)
    return _instance

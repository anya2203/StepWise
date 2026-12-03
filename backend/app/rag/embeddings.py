from __future__ import annotations

from typing import Protocol, Sequence, runtime_checkable

import numpy as np

DEFAULT_EMBEDDING_MODEL = "all-MiniLM-L6-v2"


@runtime_checkable
class EmbeddingProvider(Protocol):
    """Protocol for embedding curriculum chunks and retrieval queries."""

    model_name: str

    def embed_texts(self, texts: Sequence[str]) -> np.ndarray:
        """Return an L2-normalized float32 array of shape (len(texts), dim)."""
        ...

    def embed_query(self, query: str) -> np.ndarray:
        """Return an L2-normalized float32 vector of shape (dim,)."""
        ...


def l2_normalize(vectors: np.ndarray) -> np.ndarray:
    """L2-normalize a 1D or 2D float32 array safely without dividing by zero."""
    arr = np.asarray(vectors, dtype=np.float32)
    if arr.size == 0:
        return arr
    if arr.ndim == 1:
        norm = float(np.linalg.norm(arr))
        return arr / norm if norm > 0.0 else arr
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    norms = np.where(norms > 0.0, norms, 1.0)
    return arr / norms


class SentenceTransformerEmbedder:
    """Lazy-loading Sentence Transformers embedder producing normalized float32 vectors."""

    def __init__(self, model_name: str = DEFAULT_EMBEDDING_MODEL, device: str | None = None) -> None:
        self.model_name = model_name
        self._device = device
        self._model = None

    def _load_model(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            try:
                self._model = SentenceTransformer(
                    self.model_name,
                    device=self._device,
                    local_files_only=True,
                )
            except Exception:
                self._model = SentenceTransformer(
                    self.model_name,
                    device=self._device,
                )
        return self._model

    @property
    def dimension(self) -> int:
        model = self._load_model()
        getter = getattr(model, "get_embedding_dimension", None) or getattr(
            model, "get_sentence_embedding_dimension", None
        )
        dim = getter() if callable(getter) else None
        if dim is None:
            sample = self.embed_query("dimension probe")
            return int(sample.shape[0])
        return int(dim)

    def embed_texts(self, texts: Sequence[str]) -> np.ndarray:
        text_list = [str(t) for t in texts]
        if not text_list:
            return np.empty((0, 0), dtype=np.float32)
        model = self._load_model()
        raw = model.encode(
            text_list,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        arr = np.asarray(raw, dtype=np.float32)
        if arr.ndim == 1:
            arr = arr.reshape(1, -1)
        return l2_normalize(arr)

    def embed_query(self, query: str) -> np.ndarray:
        vecs = self.embed_texts([query])
        return vecs[0]


_EMBEDDER_CACHE: dict[str, SentenceTransformerEmbedder] = {}


def get_default_embedder(model_name: str = DEFAULT_EMBEDDING_MODEL) -> SentenceTransformerEmbedder:
    """Return a cached SentenceTransformerEmbedder instance for the requested model."""
    if model_name not in _EMBEDDER_CACHE:
        _EMBEDDER_CACHE[model_name] = SentenceTransformerEmbedder(model_name=model_name)
    return _EMBEDDER_CACHE[model_name]


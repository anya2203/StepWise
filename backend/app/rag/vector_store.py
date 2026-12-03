from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import numpy as np

from .embeddings import DEFAULT_EMBEDDING_MODEL, l2_normalize
from .schemas import CurriculumChunk

INDEX_FILENAME = "index.faiss"
CHUNKS_FILENAME = "chunks.json"
MANIFEST_FILENAME = "manifest.json"


class FaissVectorStore:
    """
    Local disk-backed FAISS vector store using exact inner product (IndexFlatIP)
    over L2-normalized embeddings (equivalent to cosine similarity).
    """

    def __init__(
        self,
        *,
        chunks: Optional[list[CurriculumChunk]] = None,
        index: Any = None,
        embedding_model: str = DEFAULT_EMBEDDING_MODEL,
        dimension: int = 0,
        manifest: Optional[dict[str, Any]] = None,
    ) -> None:
        self.chunks: list[CurriculumChunk] = list(chunks or [])
        self.index = index
        self.embedding_model = embedding_model
        self.dimension = dimension
        self.manifest: dict[str, Any] = dict(manifest or {})

    @property
    def size(self) -> int:
        return len(self.chunks)

    @property
    def is_empty(self) -> bool:
        return len(self.chunks) == 0 or self.index is None

    @classmethod
    def build(
        cls,
        chunks: list[CurriculumChunk],
        embeddings: np.ndarray,
        *,
        embedding_model: str = DEFAULT_EMBEDDING_MODEL,
    ) -> "FaissVectorStore":
        import faiss

        if not chunks:
            return cls(
                chunks=[],
                index=None,
                embedding_model=embedding_model,
                dimension=0,
                manifest={
                    "embedding_model": embedding_model,
                    "dimension": 0,
                    "chunk_count": 0,
                    "source_files": [],
                    "created_at": datetime.now(timezone.utc).isoformat(),
                },
            )

        matrix = l2_normalize(np.asarray(embeddings, dtype=np.float32))
        if matrix.ndim != 2 or matrix.shape[0] != len(chunks):
            raise ValueError(
                f"Embeddings shape {matrix.shape} does not match chunk count {len(chunks)}."
            )

        dim = int(matrix.shape[1])
        index = faiss.IndexFlatIP(dim)
        index.add(np.ascontiguousarray(matrix, dtype=np.float32))

        source_files = sorted({c.source_file for c in chunks})
        manifest = {
            "embedding_model": embedding_model,
            "dimension": dim,
            "chunk_count": len(chunks),
            "source_files": source_files,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        return cls(
            chunks=chunks,
            index=index,
            embedding_model=embedding_model,
            dimension=dim,
            manifest=manifest,
        )

    def search(
        self,
        query_vector: np.ndarray,
        *,
        top_k: int = 5,
        allowed_indices: Optional[set[int]] = None,
    ) -> list[tuple[int, float]]:
        """
        Return up to top_k (chunk_index, cosine_similarity) pairs sorted descending.
        If allowed_indices is provided, only chunk indices in that set are returned.
        """
        if self.is_empty or top_k <= 0:
            return []
        if allowed_indices is not None and len(allowed_indices) == 0:
            return []

        q = l2_normalize(np.asarray(query_vector, dtype=np.float32))
        if q.ndim == 1:
            q = q.reshape(1, -1)
        if q.shape[1] != self.dimension:
            raise ValueError(
                f"Query embedding dimension {q.shape[1]} does not match index dimension {self.dimension}."
            )

        search_k = self.size if allowed_indices is not None else min(top_k, self.size)
        scores, indices = self.index.search(np.ascontiguousarray(q, dtype=np.float32), search_k)

        hits: list[tuple[int, float]] = []
        for idx_val, score_val in zip(indices[0], scores[0]):
            idx = int(idx_val)
            if idx < 0 or idx >= self.size:
                continue
            if allowed_indices is not None and idx not in allowed_indices:
                continue
            hits.append((idx, float(score_val)))
            if len(hits) >= top_k:
                break
        return hits

    def save(self, index_dir: Path | str) -> Path:
        import faiss

        target_dir = Path(index_dir)
        target_dir.mkdir(parents=True, exist_ok=True)

        chunks_path = target_dir / CHUNKS_FILENAME
        manifest_path = target_dir / MANIFEST_FILENAME
        index_path = target_dir / INDEX_FILENAME

        chunks_payload = [c.model_dump() for c in self.chunks]
        chunks_path.write_text(
            json.dumps(chunks_payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        manifest_data = {
            **self.manifest,
            "embedding_model": self.embedding_model,
            "dimension": self.dimension,
            "chunk_count": len(self.chunks),
            "source_files": sorted({c.source_file for c in self.chunks}),
            "saved_at": datetime.now(timezone.utc).isoformat(),
        }
        manifest_path.write_text(
            json.dumps(manifest_data, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        if self.index is not None:
            faiss.write_index(self.index, str(index_path))
        elif index_path.exists():
            index_path.unlink()

        return target_dir

    @classmethod
    def load(cls, index_dir: Path | str) -> "FaissVectorStore":
        import faiss

        target_dir = Path(index_dir)
        chunks_path = target_dir / CHUNKS_FILENAME
        manifest_path = target_dir / MANIFEST_FILENAME
        index_path = target_dir / INDEX_FILENAME

        if not chunks_path.exists() or not manifest_path.exists():
            return cls()

        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        raw_chunks = json.loads(chunks_path.read_text(encoding="utf-8"))
        chunks = [CurriculumChunk.model_validate(item) for item in raw_chunks]

        embedding_model = str(manifest.get("embedding_model") or DEFAULT_EMBEDDING_MODEL)
        dimension = int(manifest.get("dimension") or 0)

        if not chunks or not index_path.exists():
            return cls(
                chunks=chunks,
                index=None,
                embedding_model=embedding_model,
                dimension=dimension,
                manifest=manifest,
            )

        index = faiss.read_index(str(index_path))
        return cls(
            chunks=chunks,
            index=index,
            embedding_model=embedding_model,
            dimension=int(index.d),
            manifest=manifest,
        )


from __future__ import annotations

from pathlib import Path
from typing import Optional

from .embeddings import DEFAULT_EMBEDDING_MODEL, EmbeddingProvider, get_default_embedder
from .keyword_retriever import BM25KeywordRetriever
from .schemas import ChunkType, CurriculumChunk, CurriculumRetrievalResult, RetrievalHit
from .vector_store import CHUNKS_FILENAME, INDEX_FILENAME, MANIFEST_FILENAME, FaissVectorStore

DEFAULT_RAG_INDEX_DIR = Path(__file__).resolve().parents[2] / "data" / "rag_index"
DEFAULT_RRF_K = 60


def reciprocal_rank_fusion(
    dense_results: list[tuple[int, float]],
    bm25_results: list[tuple[int, float]],
    *,
    rrf_k: int = DEFAULT_RRF_K,
    top_k: int = 5,
) -> list[dict[str, object]]:
    """
    Combine dense (FAISS) and keyword (BM25) ranked lists via Reciprocal Rank Fusion:
        RRF(doc) = sum_{r in rankers} 1 / (rrf_k + rank_r(doc))
    where rank_r(doc) is 1-based.
    """
    fused: dict[int, dict[str, object]] = {}

    for rank, (idx, score) in enumerate(dense_results, start=1):
        entry = fused.setdefault(
            idx,
            {
                "chunk_index": idx,
                "rrf_score": 0.0,
                "dense_score": None,
                "dense_rank": None,
                "bm25_score": None,
                "bm25_rank": None,
            },
        )
        entry["rrf_score"] = float(entry["rrf_score"]) + (1.0 / (rrf_k + rank))
        entry["dense_score"] = float(score)
        entry["dense_rank"] = rank

    for rank, (idx, score) in enumerate(bm25_results, start=1):
        entry = fused.setdefault(
            idx,
            {
                "chunk_index": idx,
                "rrf_score": 0.0,
                "dense_score": None,
                "dense_rank": None,
                "bm25_score": None,
                "bm25_rank": None,
            },
        )
        entry["rrf_score"] = float(entry["rrf_score"]) + (1.0 / (rrf_k + rank))
        entry["bm25_score"] = float(score)
        entry["bm25_rank"] = rank

    ranked = sorted(
        fused.values(),
        key=lambda item: (
            -float(item["rrf_score"]),
            -(float(item["dense_score"]) if item["dense_score"] is not None else -1.0),
            -(float(item["bm25_score"]) if item["bm25_score"] is not None else -1.0),
            int(item["chunk_index"]),
        ),
    )

    for item in ranked:
        has_dense = item["dense_rank"] is not None
        has_bm25 = item["bm25_rank"] is not None
        if has_dense and has_bm25:
            item["matched_by"] = "hybrid"
        elif has_dense:
            item["matched_by"] = "dense"
        else:
            item["matched_by"] = "bm25"

    return ranked[:top_k]


class HybridCurriculumRetriever:
    """
    Hybrid curriculum retriever combining:
      1. Dense vector retrieval (Sentence Transformers + FAISS IndexFlatIP)
      2. Keyword retrieval (BM25Okapi with math-aware tokenization)
      3. Reciprocal Rank Fusion (RRF)
      4. Curriculum metadata filtering (board, class_level, chapter, optional chunk_type/topic)
    """

    def __init__(
        self,
        vector_store: FaissVectorStore,
        *,
        embedder: Optional[EmbeddingProvider] = None,
        keyword_retriever: Optional[BM25KeywordRetriever] = None,
    ) -> None:
        self.vector_store = vector_store
        self.embedder: EmbeddingProvider = embedder or get_default_embedder(
            vector_store.embedding_model or DEFAULT_EMBEDDING_MODEL
        )
        self.keyword_retriever = keyword_retriever or BM25KeywordRetriever(vector_store.chunks)

    @classmethod
    def from_index_dir(
        cls,
        index_dir: Path | str = DEFAULT_RAG_INDEX_DIR,
        *,
        embedder: Optional[EmbeddingProvider] = None,
    ) -> "HybridCurriculumRetriever":
        store = FaissVectorStore.load(index_dir)
        return cls(store, embedder=embedder)

    def _filter_chunk_indices(
        self,
        *,
        board: str,
        class_level: int,
        chapter: str,
        chunk_type: Optional[ChunkType] = None,
        topic: Optional[str] = None,
    ) -> set[int]:
        board_norm = board.strip().lower()
        chapter_norm = chapter.strip().lower()
        topic_norm = topic.strip().lower() if topic else None

        allowed: set[int] = set()
        for idx, chunk in enumerate(self.vector_store.chunks):
            if chunk.board.strip().lower() != board_norm:
                continue
            if int(chunk.class_level) != int(class_level):
                continue
            if chunk.chapter.strip().lower() != chapter_norm:
                continue
            if chunk_type is not None and chunk.chunk_type != chunk_type:
                continue
            if topic_norm is not None and topic_norm not in chunk.topic.strip().lower():
                continue
            allowed.add(idx)
        return allowed

    def retrieve(
        self,
        query: str,
        *,
        board: str = "CBSE",
        class_level: int = 10,
        chapter: str = "Quadratic Equations",
        top_k: int = 5,
        chunk_type: Optional[ChunkType] = None,
        topic: Optional[str] = None,
        rrf_k: int = DEFAULT_RRF_K,
    ) -> CurriculumRetrievalResult:
        cleaned_query = (query or "").strip()
        warnings: list[str] = []

        if top_k <= 0:
            return CurriculumRetrievalResult(
                query=cleaned_query,
                board=board,
                class_level=class_level,
                chapter=chapter,
                top_k=top_k,
                total_indexed_chunks=self.vector_store.size,
                filtered_chunk_count=0,
                results=[],
                warnings=["top_k must be a positive integer."],
            )

        if not cleaned_query:
            return CurriculumRetrievalResult(
                query=cleaned_query,
                board=board,
                class_level=class_level,
                chapter=chapter,
                top_k=top_k,
                total_indexed_chunks=self.vector_store.size,
                filtered_chunk_count=0,
                results=[],
                warnings=["Query is empty; no retrieval performed."],
            )

        if self.vector_store.is_empty:
            return CurriculumRetrievalResult(
                query=cleaned_query,
                board=board,
                class_level=class_level,
                chapter=chapter,
                top_k=top_k,
                total_indexed_chunks=0,
                filtered_chunk_count=0,
                results=[],
                warnings=[
                    "Curriculum RAG index is empty or not yet built. "
                    "Add official CBSE/NCERT PDFs and run backend/scripts/ingest_curriculum.py."
                ],
            )

        allowed_indices = self._filter_chunk_indices(
            board=board,
            class_level=class_level,
            chapter=chapter,
            chunk_type=chunk_type,
            topic=topic,
        )

        if not allowed_indices:
            return CurriculumRetrievalResult(
                query=cleaned_query,
                board=board,
                class_level=class_level,
                chapter=chapter,
                top_k=top_k,
                total_indexed_chunks=self.vector_store.size,
                filtered_chunk_count=0,
                results=[],
                warnings=[
                    f"No indexed curriculum chunks matched filter "
                    f"(board={board!r}, class_level={class_level}, chapter={chapter!r})."
                ],
            )

        candidate_k = min(len(allowed_indices), max(top_k * 3, 15))
        query_vec = self.embedder.embed_query(cleaned_query)

        dense_results = self.vector_store.search(
            query_vec,
            top_k=candidate_k,
            allowed_indices=allowed_indices,
        )
        bm25_results = self.keyword_retriever.search(
            cleaned_query,
            top_k=candidate_k,
            allowed_indices=allowed_indices,
        )

        fused = reciprocal_rank_fusion(
            dense_results,
            bm25_results,
            rrf_k=rrf_k,
            top_k=top_k,
        )

        hits: list[RetrievalHit] = []
        for final_rank, item in enumerate(fused, start=1):
            chunk_idx = int(item["chunk_index"])
            chunk: CurriculumChunk = self.vector_store.chunks[chunk_idx]
            hits.append(
                RetrievalHit(
                    chunk=chunk,
                    rank=final_rank,
                    rrf_score=round(float(item["rrf_score"]), 6),
                    dense_score=(
                        round(float(item["dense_score"]), 6)
                        if item["dense_score"] is not None
                        else None
                    ),
                    dense_rank=(
                        int(item["dense_rank"])
                        if item["dense_rank"] is not None
                        else None
                    ),
                    bm25_score=(
                        round(float(item["bm25_score"]), 6)
                        if item["bm25_score"] is not None
                        else None
                    ),
                    bm25_rank=(
                        int(item["bm25_rank"])
                        if item["bm25_rank"] is not None
                        else None
                    ),
                    matched_by=str(item["matched_by"]),  # type: ignore[arg-type]
                )
            )

        return CurriculumRetrievalResult(
            query=cleaned_query,
            board=board,
            class_level=class_level,
            chapter=chapter,
            top_k=top_k,
            total_indexed_chunks=self.vector_store.size,
            filtered_chunk_count=len(allowed_indices),
            results=hits,
            warnings=warnings,
        )


_RETRIEVER_CACHE: dict[tuple[str, float, float, float], HybridCurriculumRetriever] = {}


def _index_mtime_signature(index_dir: Path) -> tuple[str, float, float, float]:
    resolved = str(index_dir.resolve())
    mtimes: list[float] = []
    for fname in (INDEX_FILENAME, CHUNKS_FILENAME, MANIFEST_FILENAME):
        p = index_dir / fname
        mtimes.append(p.stat().st_mtime if p.exists() else 0.0)
    return (resolved, mtimes[0], mtimes[1], mtimes[2])


def clear_retriever_cache() -> None:
    """Clear the in-memory cached retriever instances (useful in tests)."""
    _RETRIEVER_CACHE.clear()


def retrieve_curriculum_evidence(
    query: str,
    board: str = "CBSE",
    class_level: int = 10,
    chapter: str = "Quadratic Equations",
    top_k: int = 5,
    *,
    index_dir: Optional[Path | str] = None,
    embedder: Optional[EmbeddingProvider] = None,
    chunk_type: Optional[ChunkType] = None,
    topic: Optional[str] = None,
    rrf_k: int = DEFAULT_RRF_K,
) -> CurriculumRetrievalResult:
    """
    Unified StepWise curriculum retrieval API.

    Loads the persisted local FAISS + BM25 index (cached in memory per index version,
    never re-embedding chunks on each request) and returns ranked CurriculumChunks
    with full source provenance and RRF/dense/BM25 retrieval diagnostics.
    """
    target_dir = Path(index_dir) if index_dir is not None else DEFAULT_RAG_INDEX_DIR

    if embedder is not None:
        retriever = HybridCurriculumRetriever.from_index_dir(target_dir, embedder=embedder)
    else:
        sig = _index_mtime_signature(target_dir)
        retriever = _RETRIEVER_CACHE.get(sig)
        if retriever is None:
            # Drop stale cache entries for the same directory path
            stale_keys = [k for k in _RETRIEVER_CACHE if k[0] == sig[0]]
            for k in stale_keys:
                _RETRIEVER_CACHE.pop(k, None)
            retriever = HybridCurriculumRetriever.from_index_dir(target_dir)
            _RETRIEVER_CACHE[sig] = retriever

    return retriever.retrieve(
        query,
        board=board,
        class_level=class_level,
        chapter=chapter,
        top_k=top_k,
        chunk_type=chunk_type,
        topic=topic,
        rrf_k=rrf_k,
    )


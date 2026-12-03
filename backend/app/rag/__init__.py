"""StepWise independent curriculum RAG foundation for CBSE Class 10 Mathematics."""

from .chunker import chunk_document, chunk_extracted_page, classify_chunk_type, infer_topic
from .document_loader import load_curriculum_directory, load_pdf_document
from .embeddings import (
    DEFAULT_EMBEDDING_MODEL,
    EmbeddingProvider,
    SentenceTransformerEmbedder,
    get_default_embedder,
)
from .hybrid_retriever import (
    DEFAULT_RAG_INDEX_DIR,
    DEFAULT_RRF_K,
    HybridCurriculumRetriever,
    clear_retriever_cache,
    reciprocal_rank_fusion,
    retrieve_curriculum_evidence,
)
from .keyword_retriever import BM25KeywordRetriever, tokenize_math_text
from .schemas import (
    ChunkType,
    CurriculumChunk,
    CurriculumRetrievalResult,
    DocumentExtractionResult,
    ExtractedPage,
    PageStatus,
    RetrievalHit,
    SourceMetadata,
)
from .vector_store import FaissVectorStore

__all__ = [
    "BM25KeywordRetriever",
    "ChunkType",
    "CurriculumChunk",
    "CurriculumRetrievalResult",
    "DEFAULT_EMBEDDING_MODEL",
    "DEFAULT_RAG_INDEX_DIR",
    "DEFAULT_RRF_K",
    "DocumentExtractionResult",
    "EmbeddingProvider",
    "ExtractedPage",
    "FaissVectorStore",
    "HybridCurriculumRetriever",
    "PageStatus",
    "RetrievalHit",
    "SentenceTransformerEmbedder",
    "SourceMetadata",
    "chunk_document",
    "chunk_extracted_page",
    "classify_chunk_type",
    "clear_retriever_cache",
    "get_default_embedder",
    "infer_topic",
    "load_curriculum_directory",
    "load_pdf_document",
    "reciprocal_rank_fusion",
    "retrieve_curriculum_evidence",
    "tokenize_math_text",
]


from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field


ChunkType = Literal[
    "definition",
    "theorem_or_property",
    "rule_condition",
    "worked_example",
    "exercise",
    "misconception_reference",
]

PageStatus = Literal[
    "text",
    "empty",
    "image_only",
    "skipped",
    "error",
]


class SourceMetadata(BaseModel):
    """Provenance metadata and optional page/section scoping attached to a curriculum PDF."""

    source_title: str = Field(..., min_length=1)
    source_organisation: str = Field(..., min_length=1)
    board: str = "CBSE"
    class_level: int = 10
    chapter: str = "Quadratic Equations"
    source_file: str = Field(..., min_length=1)
    include_pages: Optional[list[int]] = None
    section_filter: Optional[str] = None
    page_chapters: Optional[dict[int, str]] = None


class ExtractedPage(BaseModel):
    """Text, raw audit text, and formula diagnostics extracted from a single PDF page via PyMuPDF."""

    page_number: int = Field(..., ge=1)
    text: str = ""
    raw_text: str = ""
    char_count: int = 0
    image_count: int = 0
    status: PageStatus = "text"
    warning: Optional[str] = None
    formulas_reconstructed: int = 0
    has_uncertain_formula: bool = False
    formula_warnings: list[str] = Field(default_factory=list)
    page_chapter: Optional[str] = None


class DocumentExtractionResult(BaseModel):
    """Full PyMuPDF extraction output for one PDF document, preserving warnings and failures."""

    metadata: SourceMetadata
    total_pages: int = 0
    pages: list[ExtractedPage] = Field(default_factory=list)
    empty_pages: list[int] = Field(default_factory=list)
    image_only_pages: list[int] = Field(default_factory=list)
    skipped_pages: list[int] = Field(default_factory=list)
    uncertain_formula_pages: list[int] = Field(default_factory=list)
    formulas_reconstructed: int = 0
    errors: list[str] = Field(default_factory=list)
    succeeded: bool = True


class CurriculumChunk(BaseModel):
    """Structured mathematical curriculum chunk with full source provenance."""

    chunk_id: str
    content: str = Field(..., min_length=1)
    source_title: str
    source_organisation: str
    board: str
    class_level: int
    chapter: str
    topic: str
    chunk_type: ChunkType
    page_number: int = Field(..., ge=1)
    source_file: str
    has_uncertain_formula: bool = False
    formula_warnings: list[str] = Field(default_factory=list)


class RetrievalHit(BaseModel):
    """Single ranked retrieval hit with full provenance and hybrid ranking diagnostics."""

    chunk: CurriculumChunk
    rank: int = Field(..., ge=1)
    rrf_score: float
    dense_score: Optional[float] = None
    dense_rank: Optional[int] = None
    bm25_score: Optional[float] = None
    bm25_rank: Optional[int] = None
    matched_by: Literal["hybrid", "dense", "bm25"]


class CurriculumRetrievalResult(BaseModel):
    """Response returned by retrieve_curriculum_evidence."""

    query: str
    board: str
    class_level: int
    chapter: str
    top_k: int
    total_indexed_chunks: int = 0
    filtered_chunk_count: int = 0
    results: list[RetrievalHit] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

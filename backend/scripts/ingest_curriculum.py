#!/usr/bin/env python3
"""
StepWise Curriculum Ingestion CLI.

Loads official curriculum PDFs from a target directory using PyMuPDF,
chunks mathematical explanations/rules/examples while preserving page-level provenance,
computes Sentence Transformer embeddings once, and persists a local FAISS index
alongside chunk metadata and a build manifest.

Usage (from c:\\StepWiseSeekho\\backend):
    .\\.venv\\Scripts\\python.exe scripts/ingest_curriculum.py
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.rag.chunker import chunk_document
from app.rag.document_loader import load_curriculum_directory
from app.rag.embeddings import DEFAULT_EMBEDDING_MODEL, EmbeddingProvider, SentenceTransformerEmbedder
from app.rag.hybrid_retriever import DEFAULT_RAG_INDEX_DIR
from app.rag.schemas import CurriculumChunk
from app.rag.vector_store import FaissVectorStore

DEFAULT_CURRICULUM_DIR = BACKEND_ROOT / "data" / "curriculum" / "cbse_10_quadratics"


def ingest_curriculum(
    *,
    input_dir: Path = DEFAULT_CURRICULUM_DIR,
    output_dir: Path = DEFAULT_RAG_INDEX_DIR,
    board: str = "CBSE",
    class_level: int = 10,
    chapter: str = "Quadratic Equations",
    model_name: str = DEFAULT_EMBEDDING_MODEL,
    max_chunk_chars: int = 1100,
    embedder: Optional[EmbeddingProvider] = None,
) -> dict[str, object]:
    """Run end-to-end curriculum PDF extraction, math chunking, embedding, and FAISS persistence."""
    extractions = load_curriculum_directory(
        input_dir,
        board=board,
        class_level=class_level,
        chapter=chapter,
    )

    summary: dict[str, object] = {
        "input_dir": str(input_dir),
        "output_dir": str(output_dir),
        "board": board,
        "class_level": class_level,
        "chapter": chapter,
        "pdf_count": len(extractions),
        "total_pages": 0,
        "empty_pages": {},
        "image_only_pages": {},
        "skipped_pages": {},
        "uncertain_formula_pages": {},
        "formulas_reconstructed": 0,
        "errors": [],
        "chunk_count": 0,
        "chunk_type_counts": {},
        "embedding_model": embedder.model_name if embedder is not None else model_name,
        "index_saved": False,
    }

    if not extractions:
        return summary

    all_chunks: list[CurriculumChunk] = []
    empty_pages_map: dict[str, list[int]] = {}
    image_only_map: dict[str, list[int]] = {}
    skipped_pages_map: dict[str, list[int]] = {}
    uncertain_formula_map: dict[str, list[int]] = {}
    errors: list[str] = []
    total_pages = 0
    total_formulas = 0

    for result in extractions:
        fname = result.metadata.source_file
        total_pages += result.total_pages
        total_formulas += result.formulas_reconstructed
        if result.empty_pages:
            empty_pages_map[fname] = list(result.empty_pages)
        if result.image_only_pages:
            image_only_map[fname] = list(result.image_only_pages)
        if result.skipped_pages:
            skipped_pages_map[fname] = list(result.skipped_pages)
        if result.uncertain_formula_pages:
            uncertain_formula_map[fname] = list(result.uncertain_formula_pages)
        if result.errors:
            errors.extend(result.errors)
        all_chunks.extend(chunk_document(result, max_chunk_chars=max_chunk_chars))

    chunk_type_counts: dict[str, int] = {}
    for ch in all_chunks:
        chunk_type_counts[ch.chunk_type] = chunk_type_counts.get(ch.chunk_type, 0) + 1

    summary["total_pages"] = total_pages
    summary["empty_pages"] = empty_pages_map
    summary["image_only_pages"] = image_only_map
    summary["skipped_pages"] = skipped_pages_map
    summary["uncertain_formula_pages"] = uncertain_formula_map
    summary["formulas_reconstructed"] = total_formulas
    summary["errors"] = errors
    summary["chunk_count"] = len(all_chunks)
    summary["chunk_type_counts"] = chunk_type_counts

    if not all_chunks:
        return summary

    active_embedder = embedder or SentenceTransformerEmbedder(model_name=model_name)
    texts_to_embed = [f"{c.topic} ({c.chunk_type}): {c.content}" for c in all_chunks]
    embeddings = active_embedder.embed_texts(texts_to_embed)

    store = FaissVectorStore.build(
        all_chunks,
        embeddings,
        embedding_model=active_embedder.model_name,
    )
    store.save(output_dir)
    summary["index_saved"] = True
    summary["dimension"] = store.dimension
    return summary


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Ingest CBSE Class 10 Quadratic Equations curriculum PDFs into StepWise's local FAISS RAG index."
    )
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=DEFAULT_CURRICULUM_DIR,
        help=f"Directory containing official curriculum PDFs (default: {DEFAULT_CURRICULUM_DIR})",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_RAG_INDEX_DIR,
        help=f"Directory where FAISS index and chunk metadata are persisted (default: {DEFAULT_RAG_INDEX_DIR})",
    )
    parser.add_argument("--board", default="CBSE", help="Curriculum board (default: CBSE)")
    parser.add_argument("--class-level", type=int, default=10, help="Class level (default: 10)")
    parser.add_argument("--chapter", default="Quadratic Equations", help="Chapter name (default: Quadratic Equations)")
    parser.add_argument(
        "--model",
        default=DEFAULT_EMBEDDING_MODEL,
        help=f"Sentence Transformers model name (default: {DEFAULT_EMBEDDING_MODEL})",
    )
    parser.add_argument(
        "--max-chunk-chars",
        type=int,
        default=1100,
        help="Soft maximum character budget per mathematical chunk (default: 1100)",
    )
    args = parser.parse_args(argv)

    summary = ingest_curriculum(
        input_dir=args.input_dir,
        output_dir=args.output_dir,
        board=args.board,
        class_level=args.class_level,
        chapter=args.chapter,
        model_name=args.model,
        max_chunk_chars=args.max_chunk_chars,
    )

    print(json.dumps(summary, indent=2, ensure_ascii=False))

    if summary["pdf_count"] == 0:
        print(
            f"\nNo PDF files found in '{args.input_dir}'. "
            "Place official CBSE/NCERT Quadratic Equations PDFs there and re-run this script.",
            file=sys.stderr,
        )
        return 0

    if not summary["index_saved"]:
        print(
            "\nPDFs were inspected, but no text chunks could be extracted (pages may be empty or scanned images).",
            file=sys.stderr,
        )
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())


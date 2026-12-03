from __future__ import annotations

import json
from pathlib import Path

import pymupdf
import numpy as np
import pytest

from app.rag.embeddings import DEFAULT_EMBEDDING_MODEL, get_default_embedder
from app.rag.hybrid_retriever import (
    clear_retriever_cache,
    reciprocal_rank_fusion,
    retrieve_curriculum_evidence,
)
from app.rag.keyword_retriever import BM25KeywordRetriever, tokenize_math_text
from app.rag.schemas import CurriculumChunk
from app.rag.vector_store import FaissVectorStore
from scripts.ingest_curriculum import ingest_curriculum


def _create_synthetic_retrieval_pdf(pdf_path: Path) -> Path:
    """Create a synthetic Class 10 Quadratic Equations PDF fixture for end-to-end retrieval tests."""
    doc = pymupdf.open()

    p1 = doc.new_page()
    p1.insert_textbox(
        pymupdf.Rect(50, 50, 540, 760),
        (
            "Definition: Standard Form of a Quadratic Equation\n"
            "Any equation of the form ax^2 + bx + c = 0 where a, b, c are real numbers and a != 0 "
            "is called a quadratic equation of degree 2.\n\n"
            "Property: Zero-Product Property\n"
            "If (x - p)(x - q) = 0 then either x - p = 0 or x - q = 0. "
            "This property applies only when the right-hand side equals zero."
        ),
        fontsize=11,
    )

    p2 = doc.new_page()
    p2.insert_textbox(
        pymupdf.Rect(50, 50, 540, 760),
        (
            "Rule: Discriminant and Nature of Roots\n"
            "The discriminant D = b² - 4ac determines the nature of roots of ax² + bx + c = 0:\n"
            "Case 1: D > 0 gives two distinct real roots.\n"
            "Case 2: D = 0 gives two equal real roots.\n"
            "Case 3: D < 0 gives no real roots.\n\n"
            "Caution: Common Misconception — Applying Zero-Product to Non-Zero RHS\n"
            "Do not set each factor equal to a non-zero constant. "
            "From (x - 2)(x - 3) = 6, writing x - 2 = 6 or x - 3 = 6 is invalid. "
            "Always rearrange to standard form with RHS equal to 0 first."
        ),
        fontsize=11,
    )

    p3 = doc.new_page()
    p3.insert_textbox(
        pymupdf.Rect(50, 50, 540, 760),
        (
            "Worked Example 1: Solve x^2 - 7x + 12 = 0 by factorisation.\n"
            "Solution:\n"
            "Step 1: Find two integers whose sum is -7 and product is 12: -3 and -4.\n"
            "Step 2: Rewrite as (x - 3)(x - 4) = 0.\n"
            "Step 3: Using the zero-product property, x = 3 or x = 4.\n\n"
            "Theorem: Quadratic Formula\n"
            "When b^2 - 4ac >= 0, the roots of ax^2 + bx + c = 0 are given by "
            "x = (-b ± sqrt(b^2 - 4ac)) / (2a)."
        ),
        fontsize=11,
    )

    doc.save(str(pdf_path))
    doc.close()
    return pdf_path


@pytest.fixture(scope="module")
def sbert_embedder():
    return get_default_embedder(DEFAULT_EMBEDDING_MODEL)


def test_sentence_transformer_embeddings_are_normalized_and_semantically_ordered(sbert_embedder):
    texts = [
        "For ax^2 + bx + c = 0, if the discriminant b^2 - 4ac > 0, the quadratic equation has two distinct real roots.",
        "The circumference of a circle with radius r is equal to 2 * pi * r.",
    ]
    vecs = sbert_embedder.embed_texts(texts)
    assert vecs.dtype == np.float32
    assert vecs.shape[0] == 2
    assert vecs.shape[1] == 384  # all-MiniLM-L6-v2 output dimensionality

    norms = np.linalg.norm(vecs, axis=1)
    assert np.allclose(norms, 1.0, atol=1e-4)

    q = sbert_embedder.embed_query("when does a quadratic equation have two distinct real roots")
    sim_quad = float(np.dot(q, vecs[0]))
    sim_circle = float(np.dot(q, vecs[1]))
    assert sim_quad > sim_circle + 0.15


def test_math_tokenizer_and_bm25_keyword_retrieval():
    tokens = tokenize_math_text("If D = b² − 4ac and a ≠ 0 then D > 0.")
    assert "b^2" in tokens
    assert "4ac" in tokens
    assert "a!=0" in tokens
    assert "d>0" in tokens

    chunks = [
        CurriculumChunk(
            chunk_id="chk-001",
            content="The discriminant D = b² − 4ac decides whether roots are distinct, equal, or non-real.",
            source_title="Synthetic Fixture",
            source_organisation="StepWise Test Suite",
            board="CBSE",
            class_level=10,
            chapter="Quadratic Equations",
            topic="Discriminant and Nature of Roots",
            chunk_type="rule_condition",
            page_number=2,
            source_file="synthetic.pdf",
        ),
        CurriculumChunk(
            chunk_id="chk-002",
            content="By the zero-product property, (x - p)(x - q) = 0 implies x = p or x = q.",
            source_title="Synthetic Fixture",
            source_organisation="StepWise Test Suite",
            board="CBSE",
            class_level=10,
            chapter="Quadratic Equations",
            topic="Factorisation and Zero-Product Property",
            chunk_type="theorem_or_property",
            page_number=1,
            source_file="synthetic.pdf",
        ),
    ]

    bm25 = BM25KeywordRetriever(chunks)
    disc_hits = bm25.search("b^2 - 4ac discriminant", top_k=2)
    assert len(disc_hits) >= 1
    assert disc_hits[0][0] == 0

    zp_hits = bm25.search("zero-product property", top_k=2)
    assert len(zp_hits) >= 1
    assert zp_hits[0][0] == 1


def test_reciprocal_rank_fusion_promotes_hybrid_consensus():
    dense = [(2, 0.92), (0, 0.85), (1, 0.70)]
    bm25 = [(0, 8.4), (3, 5.1), (2, 2.2)]

    fused = reciprocal_rank_fusion(dense, bm25, rrf_k=60, top_k=4)
    # Chunk 0: dense rank 2 + bm25 rank 1 -> 1/62 + 1/61
    # Chunk 2: dense rank 1 + bm25 rank 3 -> 1/61 + 1/63
    # Chunk 0 should slightly edge out Chunk 2, and both should beat single-retriever hits 1 and 3.
    assert [item["chunk_index"] for item in fused[:2]] == [0, 2]
    assert fused[0]["matched_by"] == "hybrid"
    assert fused[1]["matched_by"] == "hybrid"

    single_matches = {item["chunk_index"]: item["matched_by"] for item in fused[2:]}
    assert single_matches[3] == "bm25"
    assert single_matches[1] == "dense"


def test_faiss_vector_store_persists_and_reloads_identically(tmp_path: Path, sbert_embedder):
    chunks = [
        CurriculumChunk(
            chunk_id="chk-a",
            content="Standard form of a quadratic equation is ax^2 + bx + c = 0 with a != 0.",
            source_title="Synthetic Fixture",
            source_organisation="StepWise Test Suite",
            board="CBSE",
            class_level=10,
            chapter="Quadratic Equations",
            topic="Standard Form and Definition",
            chunk_type="definition",
            page_number=1,
            source_file="synthetic.pdf",
        ),
        CurriculumChunk(
            chunk_id="chk-b",
            content="If the discriminant D = b^2 - 4ac is less than zero, there are no real roots.",
            source_title="Synthetic Fixture",
            source_organisation="StepWise Test Suite",
            board="CBSE",
            class_level=10,
            chapter="Quadratic Equations",
            topic="Discriminant and Nature of Roots",
            chunk_type="rule_condition",
            page_number=2,
            source_file="synthetic.pdf",
        ),
    ]
    embeddings = sbert_embedder.embed_texts([c.content for c in chunks])
    store = FaissVectorStore.build(chunks, embeddings, embedding_model=sbert_embedder.model_name)

    index_dir = tmp_path / "persisted_index"
    store.save(index_dir)

    reloaded = FaissVectorStore.load(index_dir)
    assert reloaded.size == 2
    assert reloaded.dimension == 384
    assert reloaded.embedding_model == DEFAULT_EMBEDDING_MODEL

    q = sbert_embedder.embed_query("when are there no real roots for a quadratic")
    original_hits = store.search(q, top_k=2)
    reloaded_hits = reloaded.search(q, top_k=2)
    assert reloaded_hits[0][0] == 1
    assert original_hits[0][0] == reloaded_hits[0][0]
    assert np.isclose(original_hits[0][1], reloaded_hits[0][1], atol=1e-5)


def test_end_to_end_hybrid_retrieve_curriculum_evidence_and_filtering(tmp_path: Path, sbert_embedder):
    clear_retriever_cache()
    pdf_dir = tmp_path / "curriculum_pdfs"
    pdf_dir.mkdir()
    index_dir = tmp_path / "rag_index"

    pdf_name = "synthetic_cbse10_quadratics.pdf"
    _create_synthetic_retrieval_pdf(pdf_dir / pdf_name)
    (pdf_dir / "manifest.json").write_text(
        json.dumps(
            {
                pdf_name: {
                    "source_title": "Synthetic CBSE Class 10 Quadratics Test Fixture",
                    "source_organisation": "StepWise Test Suite",
                    "board": "CBSE",
                    "class_level": 10,
                    "chapter": "Quadratic Equations",
                }
            }
        ),
        encoding="utf-8",
    )

    summary = ingest_curriculum(
        input_dir=pdf_dir,
        output_dir=index_dir,
        embedder=sbert_embedder,
    )
    assert summary["index_saved"] is True
    assert summary["chunk_count"] >= 5

    # Query 1: Discriminant / equal real roots
    res_disc = retrieve_curriculum_evidence(
        "discriminant b^2 - 4ac condition for two equal real roots",
        board="CBSE",
        class_level=10,
        chapter="Quadratic Equations",
        top_k=3,
        index_dir=index_dir,
    )
    assert len(res_disc.results) >= 1
    top_disc = res_disc.results[0]
    assert top_disc.rank == 1
    assert top_disc.matched_by == "hybrid"
    assert "discriminant" in top_disc.chunk.content.lower()
    assert top_disc.chunk.page_number == 2
    assert top_disc.chunk.source_file == pdf_name
    assert top_disc.chunk.source_title == "Synthetic CBSE Class 10 Quadratics Test Fixture"
    assert top_disc.chunk.source_organisation == "StepWise Test Suite"

    # Query 2: Zero-product misconception with non-zero RHS
    res_misconception = retrieve_curriculum_evidence(
        "why is it wrong to set each factor equal to 6 when RHS is not zero",
        board="CBSE",
        class_level=10,
        chapter="Quadratic Equations",
        top_k=3,
        index_dir=index_dir,
    )
    assert len(res_misconception.results) >= 1
    assert any(
        hit.chunk.chunk_type == "misconception_reference" and "(x - 2)(x - 3) = 6" in hit.chunk.content
        for hit in res_misconception.results[:2]
    )

    # Query 3: Worked example filter
    res_example = retrieve_curriculum_evidence(
        "solve x^2 - 7x + 12 = 0 by factorisation",
        board="CBSE",
        class_level=10,
        chapter="Quadratic Equations",
        top_k=2,
        chunk_type="worked_example",
        index_dir=index_dir,
    )
    assert len(res_example.results) == 1
    assert res_example.results[0].chunk.chunk_type == "worked_example"
    assert res_example.results[0].chunk.page_number == 3

    # Query 4: Metadata filter mismatch must not leak Quadratic Equations chunks
    res_other_chapter = retrieve_curriculum_evidence(
        "discriminant b^2 - 4ac",
        board="CBSE",
        class_level=10,
        chapter="Triangles",
        top_k=3,
        index_dir=index_dir,
    )
    assert res_other_chapter.results == []
    assert res_other_chapter.filtered_chunk_count == 0
    assert len(res_other_chapter.warnings) == 1

    # Query 5: Empty query and empty index graceful handling
    res_empty_query = retrieve_curriculum_evidence("   ", index_dir=index_dir)
    assert res_empty_query.results == []
    assert len(res_empty_query.warnings) == 1

    res_missing_index = retrieve_curriculum_evidence(
        "quadratic formula",
        index_dir=tmp_path / "nonexistent_index_dir",
    )
    assert res_missing_index.results == []
    assert res_missing_index.total_indexed_chunks == 0
    assert len(res_missing_index.warnings) == 1


def test_official_curriculum_index_five_evaluation_queries_regression():
    index_dir = Path(__file__).resolve().parents[1] / "data" / "rag_index"
    if not (index_dir / "index.faiss").exists():
        pytest.skip("Persisted official curriculum RAG index not built.")

    clear_retriever_cache()

    # 1. Zero-Product Property and its conditions -> NCERT factorisation / equating each factor to zero
    q1 = retrieve_curriculum_evidence("Zero-Product Property and its conditions", top_k=5, index_dir=index_dir)
    assert len(q1.results) == 5
    assert any("equating each factor to zero" in h.chunk.content.lower() for h in q1.results[:2])
    assert all("pair of linear equations" not in h.chunk.content.lower() for h in q1.results)

    # 2. Standard form of a quadratic equation -> NCERT 4.2 definition (p.2) + 4.5 Summary #1 (p.10) + CBSE syllabus p.4
    q2 = retrieve_curriculum_evidence("Standard form of a quadratic equation", top_k=5, index_dir=index_dir)
    assert {h.chunk.page_number for h in q2.results[:2]} == {2, 10}
    assert all(h.chunk.source_file == "jemh104.pdf" and h.chunk.chunk_type == "definition" for h in q2.results[:2])
    assert all("a ≠ 0" in h.chunk.content for h in q2.results[:2])
    assert all("trigonometric" not in h.chunk.content.lower() for h in q2.results)
    assert all("question paper design" not in h.chunk.content.lower() for h in q2.results)

    # 3. Discriminant and nature of roots -> NCERT examples, 4.5 Summary #5, and formal definition on p.8
    q3 = retrieve_curriculum_evidence("Discriminant and nature of roots", top_k=5, index_dir=index_dir)
    assert any("b^2 - 4ac is called the discriminant" in h.chunk.content.lower() for h in q3.results)
    assert any(h.chunk.page_number == 10 and "two distinct real roots" in h.chunk.content.lower() for h in q3.results)

    # 4. Quadratic formula -> exact reconstructed formula at Rank 1 (p.10) and in Top 3 (p.7)
    q4 = retrieve_curriculum_evidence("Quadratic formula", top_k=5, index_dir=index_dir)
    assert q4.results[0].chunk.source_file == "jemh104.pdf"
    assert q4.results[0].chunk.page_number == 10
    assert "(-b ± √(b^2 - 4ac))/(2a)" in q4.results[0].chunk.content
    assert all("coordinate geometry" not in h.chunk.content.lower() for h in q4.results)

    # 5. Current syllabus scope for Quadratic Equations -> CBSE syllabus p.4 ONLY at Rank 1
    q5 = retrieve_curriculum_evidence("Current syllabus scope for Quadratic Equations", top_k=5, index_dir=index_dir)
    assert q5.results[0].chunk.source_file == "Maths_SecP1X_2026-27.pdf"
    assert q5.results[0].chunk.page_number == 4
    cbse_pages = {h.chunk.page_number for h in q5.results if h.chunk.source_file == "Maths_SecP1X_2026-27.pdf"}
    assert cbse_pages == {4}



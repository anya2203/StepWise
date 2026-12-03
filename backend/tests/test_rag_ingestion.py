from __future__ import annotations

import io
import json
from pathlib import Path

import pymupdf
import numpy as np
from PIL import Image

from app.rag.chunker import chunk_document, classify_chunk_type, infer_topic
from app.rag.document_loader import load_curriculum_directory, load_pdf_document
from app.rag.schemas import SourceMetadata
from scripts.ingest_curriculum import ingest_curriculum


class _DeterministicTestEmbedder:
    """Fast deterministic embedder used purely for isolated ingestion pipeline unit tests."""

    model_name = "deterministic-test-embedder"

    def embed_texts(self, texts):
        vecs = [self.embed_query(t) for t in texts]
        return np.vstack(vecs).astype(np.float32)

    def embed_query(self, query: str) -> np.ndarray:
        vec = np.zeros(16, dtype=np.float32)
        for token in query.lower().split():
            vec[hash(token) % 16] += 1.0
        norm = float(np.linalg.norm(vec))
        return vec / norm if norm > 0 else vec


def _build_synthetic_quadratics_pdf(pdf_path: Path) -> Path:
    """
    Create a clearly labeled synthetic multi-page test PDF covering:
      Page 1: Standard form definition & zero-product rule
      Page 2: Discriminant condition & common misconception reference
      Page 3: Blank / empty page
      Page 4: Image-only page (no extractable text)
      Page 5: Worked example by factorisation
    """
    doc = pymupdf.open()

    # Page 1: Definition + Zero-Product Property
    p1 = doc.new_page()
    p1_text = (
        "Definition: Standard Form of a Quadratic Equation\n"
        "A quadratic equation in the variable x is an equation of the form\n"
        "ax^2 + bx + c = 0\n"
        "where a, b, c are real numbers and a != 0.\n\n"
        "Property: Zero-Product Property\n"
        "If the product of two real factors equals zero, (x - p)(x - q) = 0,\n"
        "then at least one factor must be zero: x - p = 0 or x - q = 0."
    )
    p1.insert_textbox(pymupdf.Rect(50, 50, 540, 760), p1_text, fontsize=11)

    # Page 2: Discriminant + Misconception Reference
    p2 = doc.new_page()
    p2_text = (
        "Rule: Discriminant and Nature of Roots\n"
        "For ax^2 + bx + c = 0 (a != 0), the discriminant is D = b^2 - 4ac.\n"
        "Case 1: If D > 0, the equation has two distinct real roots.\n"
        "Case 2: If D = 0, the equation has two equal real roots.\n"
        "Case 3: If D < 0, the equation has no real roots.\n\n"
        "Caution: Common Misconception with Non-Zero Right-Hand Side\n"
        "Students cannot set each factor equal to a non-zero constant k.\n"
        "For example, from (x - 2)(x - 3) = 6, it is wrong to write x - 2 = 6 or x - 3 = 6.\n"
        "First rewrite the equation so the right-hand side must equal 0."
    )
    p2.insert_textbox(pymupdf.Rect(50, 50, 540, 760), p2_text, fontsize=11)

    # Page 3: Completely blank page
    doc.new_page()

    # Page 4: Image-only page (embedded synthetic PNG, no text)
    p4 = doc.new_page()
    img = Image.new("RGB", (200, 120), color=(230, 235, 240))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    p4.insert_image(pymupdf.Rect(72, 72, 272, 192), stream=buf.getvalue())

    # Page 5: Worked Example
    p5 = doc.new_page()
    p5_text = (
        "Worked Example 1: Solve x^2 - 5x + 6 = 0 by factorisation.\n"
        "Solution:\n"
        "Step 1: Split the middle term -5x as -2x - 3x because (-2)(-3) = 6.\n"
        "Step 2: Factor as (x - 2)(x - 3) = 0.\n"
        "Step 3: Apply the zero-product property to obtain x = 2 or x = 3."
    )
    p5.insert_textbox(pymupdf.Rect(50, 50, 540, 760), p5_text, fontsize=11)

    doc.save(str(pdf_path))
    doc.close()
    return pdf_path


def test_pdf_extraction_preserves_pages_and_flags_empty_and_image_only(tmp_path: Path):
    pdf_path = _build_synthetic_quadratics_pdf(tmp_path / "synthetic_quadratics_fixture.pdf")

    meta = SourceMetadata(
        source_title="Synthetic Quadratics Test Fixture",
        source_organisation="StepWise Test Suite",
        board="CBSE",
        class_level=10,
        chapter="Quadratic Equations",
        source_file=pdf_path.name,
    )
    extraction = load_pdf_document(pdf_path, metadata=meta)

    assert extraction.succeeded is True
    assert extraction.errors == []
    assert extraction.total_pages == 5
    assert [p.page_number for p in extraction.pages] == [1, 2, 3, 4, 5]

    assert extraction.empty_pages == [3]
    assert extraction.image_only_pages == [4]
    assert extraction.pages[0].status == "text"
    assert extraction.pages[1].status == "text"
    assert extraction.pages[2].status == "empty"
    assert extraction.pages[3].status == "image_only"
    assert extraction.pages[3].warning is not None
    assert "image-only" in extraction.pages[3].warning.lower()
    assert extraction.pages[4].status == "text"


def test_pdf_extraction_reports_missing_and_corrupted_files_explicitly(tmp_path: Path):
    missing = load_pdf_document(tmp_path / "does_not_exist.pdf")
    assert missing.succeeded is False
    assert len(missing.errors) == 1
    assert "not found" in missing.errors[0].lower()

    corrupted_path = tmp_path / "corrupted.pdf"
    corrupted_path.write_bytes(b"this is definitely not a valid pdf stream")
    corrupted = load_pdf_document(corrupted_path)
    assert corrupted.succeeded is False
    assert len(corrupted.errors) == 1
    assert "failed to open pdf" in corrupted.errors[0].lower()


def test_directory_loader_applies_manifest_metadata_and_chunks_math_units(tmp_path: Path):
    pdf_name = "synthetic_fixture_ch4.pdf"
    _build_synthetic_quadratics_pdf(tmp_path / pdf_name)

    manifest = {
        pdf_name: {
            "source_title": "Synthetic Class 10 Quadratic Equations Test Fixture",
            "source_organisation": "StepWise Test Suite",
            "board": "CBSE",
            "class_level": 10,
            "chapter": "Quadratic Equations",
        }
    }
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    extractions = load_curriculum_directory(tmp_path)
    assert len(extractions) == 1
    extraction = extractions[0]
    assert extraction.metadata.source_title == "Synthetic Class 10 Quadratic Equations Test Fixture"
    assert extraction.metadata.source_organisation == "StepWise Test Suite"

    chunks = chunk_document(extraction)
    assert len(chunks) >= 4

    # Empty page 3 and image-only page 4 must not emit junk chunks
    chunk_pages = {c.page_number for c in chunks}
    assert 3 not in chunk_pages
    assert 4 not in chunk_pages
    assert {1, 2, 5}.issubset(chunk_pages)

    # Every chunk must preserve all required provenance and curriculum metadata fields
    for ch in chunks:
        assert ch.chunk_id.startswith("chk-")
        assert ch.content.strip() != ""
        assert ch.source_title == "Synthetic Class 10 Quadratic Equations Test Fixture"
        assert ch.source_organisation == "StepWise Test Suite"
        assert ch.board == "CBSE"
        assert ch.class_level == 10
        assert ch.chapter == "Quadratic Equations"
        assert ch.topic != ""
        assert ch.chunk_type in {
            "definition",
            "theorem_or_property",
            "rule_condition",
            "worked_example",
            "exercise",
            "misconception_reference",
        }
        assert ch.page_number >= 1
        assert ch.source_file == pdf_name

    # Formula must stay bound with its condition (ax^2 + bx + c = 0 and a != 0 together)
    standard_form_chunks = [c for c in chunks if "ax^2 + bx + c = 0" in c.content]
    assert standard_form_chunks, "Expected chunk containing standard form equation"
    assert any("a != 0" in c.content for c in standard_form_chunks)

    # Worked example prompt and solution must remain intact in the same chunk
    worked_chunks = [c for c in chunks if c.chunk_type == "worked_example"]
    assert len(worked_chunks) == 1
    assert "x^2 - 5x + 6 = 0" in worked_chunks[0].content
    assert "x = 2 or x = 3" in worked_chunks[0].content

    # Misconception reference must be classified cleanly
    misconception_chunks = [c for c in chunks if c.chunk_type == "misconception_reference"]
    assert len(misconception_chunks) >= 1
    assert "(x - 2)(x - 3) = 6" in misconception_chunks[0].content


def test_chunk_classifiers_cover_quadratic_concepts():
    assert classify_chunk_type("Definition: ax^2 + bx + c = 0 is called a quadratic equation.") == "definition"
    assert classify_chunk_type("Rule: If D > 0, there are two distinct real roots.") == "rule_condition"
    assert classify_chunk_type("Caution: Common mistake — do not set factors equal to 6.") == "misconception_reference"
    assert classify_chunk_type("Exercise 4.1: Find the roots of x^2 - 9 = 0.") == "exercise"
    assert infer_topic("The discriminant D = b^2 - 4ac determines the nature of roots.") == "Discriminant and Nature of Roots"
    assert infer_topic("Use the quadratic formula x = (-b +/- sqrt(b^2 - 4ac)) / 2a.") == "Quadratic Formula"


def test_ingest_curriculum_handles_empty_dir_and_builds_persisted_index(tmp_path: Path):
    empty_in = tmp_path / "empty_pdfs"
    empty_in.mkdir()
    out_dir = tmp_path / "rag_index"

    empty_summary = ingest_curriculum(
        input_dir=empty_in,
        output_dir=out_dir,
        embedder=_DeterministicTestEmbedder(),
    )
    assert empty_summary["pdf_count"] == 0
    assert empty_summary["index_saved"] is False

    pdf_dir = tmp_path / "synthetic_pdfs"
    pdf_dir.mkdir()
    _build_synthetic_quadratics_pdf(pdf_dir / "synthetic_quadratics.pdf")

    built_summary = ingest_curriculum(
        input_dir=pdf_dir,
        output_dir=out_dir,
        embedder=_DeterministicTestEmbedder(),
    )
    assert built_summary["pdf_count"] == 1
    assert built_summary["total_pages"] == 5
    assert built_summary["empty_pages"] == {"synthetic_quadratics.pdf": [3]}
    assert built_summary["image_only_pages"] == {"synthetic_quadratics.pdf": [4]}
    assert built_summary["index_saved"] is True
    assert built_summary["chunk_count"] >= 4
    assert (out_dir / "index.faiss").exists()
    assert (out_dir / "chunks.json").exists()
    assert (out_dir / "manifest.json").exists()


def test_pua_normalization_and_unmapped_pua_uncertainty_flag():
    from app.rag.math_pdf_extractor import normalize_math_text

    text, warnings = normalize_math_text("ax2 + bx + c = 0, a \uf0b9 0, b2 \uf02d 4ac \uf0b3 0, \uf061, \uf0b1, \uf0d0APB")
    assert warnings == []
    assert "a ≠ 0" in text
    assert "b2 - 4ac ≥ 0" in text
    assert "α" in text
    assert "±" in text
    assert "∠APB" in text

    italic_norm, italic_warn = normalize_math_text("𝑎𝑥2 + 𝑏𝑥 + 𝑐 = 0, (𝑎 ≠ 0)")
    assert italic_warn == []
    assert "ax2 + bx + c = 0" in italic_norm

    # Unknown PUA character must NEVER be guessed; must emit explicit warning
    bad_text, bad_warnings = normalize_math_text("x = \ue123")
    assert "\ue123" in bad_text
    assert len(bad_warnings) == 1
    assert "U+E123" in bad_warnings[0]


def test_running_header_and_blank_note_page_excluded(tmp_path: Path):
    pdf_path = tmp_path / "header_and_note_fixture.pdf"
    doc = pymupdf.open()

    p1 = doc.new_page()
    p1.insert_textbox(
        pymupdf.Rect(50, 20, 540, 760),
        (
            "QUADRATIC EQUATIONS 47\n\n"
            "4.2 Quadratic Equations\n"
            "A quadratic equation in the variable x is an equation of the form ax^2 + bx + c = 0, "
            "where a, b, c are real numbers, a != 0. For example, 2x^2 + x - 300 = 0 is a quadratic equation.\n\n"
            "Reprint 2026-27"
        ),
        fontsize=11,
    )

    p2 = doc.new_page()
    p2.insert_textbox(
        pymupdf.Rect(50, 20, 540, 760),
        "48\nMATHEMATICS\nNOTE\nReprint 2026-27",
        fontsize=11,
    )
    doc.save(str(pdf_path))
    doc.close()

    extraction = load_pdf_document(pdf_path)
    assert extraction.empty_pages == [2]
    assert extraction.pages[1].status == "empty"
    # Raw text must remain preserved for auditability even when normalized text is empty
    assert "NOTE" in extraction.pages[1].raw_text

    chunks = chunk_document(extraction)
    assert len(chunks) == 1
    assert chunks[0].page_number == 1
    assert chunks[0].chunk_type == "definition"
    assert "QUADRATIC EQUATIONS 47" not in chunks[0].content
    assert "Reprint 2026-27" not in chunks[0].content


def test_chunk_classification_for_example_phrase_and_exercise_referencing_example():
    sec_4_2 = (
        "4.2 Quadratic Equations\n"
        "A quadratic equation in the variable x is an equation of the form ax^2 + bx + c = 0, "
        "where a, b, c are real numbers, a ≠ 0. For example, 2x^2 + x - 300 = 0 is a quadratic equation."
    )
    assert classify_chunk_type(sec_4_2) == "definition"

    ex_4_2 = (
        "EXERCISE 4.2\n"
        "1. Find the roots of the following quadratic equations by factorisation:\n"
        "(i) x^2 - 3x - 10 = 0\n"
        "2. Solve the problems given in Example 1."
    )
    assert classify_chunk_type(ex_4_2) == "exercise"


def test_page_level_selection_prevents_cross_chapter_contamination(tmp_path: Path):
    pdf_path = tmp_path / "multi_unit_syllabus.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_textbox(
        pymupdf.Rect(50, 50, 540, 760),
        "UNIT I: NUMBER SYSTEMS\nFundamental Theorem of Arithmetic and irrationality of sqrt(2).",
        fontsize=11,
    )
    doc.new_page().insert_textbox(
        pymupdf.Rect(50, 50, 540, 760),
        "UNIT II: QUADRATIC EQUATIONS\nStandard form ax^2 + bx + c = 0 (a != 0) and discriminant.",
        fontsize=11,
    )
    doc.new_page().insert_textbox(
        pymupdf.Rect(50, 50, 540, 760),
        "UNIT V: TRIGONOMETRY\nProof and applications of the identity sin^2(A) + cos^2(A) = 1.",
        fontsize=11,
    )
    doc.save(str(pdf_path))
    doc.close()

    (tmp_path / "manifest.json").write_text(
        json.dumps(
            {
                pdf_path.name: {
                    "source_title": "Synthetic Multi-Unit Syllabus",
                    "source_organisation": "StepWise Test Suite",
                    "board": "CBSE",
                    "class_level": 10,
                    "chapter": "Quadratic Equations",
                    "include_pages": [2],
                }
            }
        ),
        encoding="utf-8",
    )

    extractions = load_curriculum_directory(tmp_path)
    assert len(extractions) == 1
    ext = extractions[0]
    assert ext.skipped_pages == [1, 3]
    assert ext.pages[0].status == "skipped"
    assert ext.pages[1].status == "text"
    assert ext.pages[2].status == "skipped"

    chunks = chunk_document(ext)
    assert len(chunks) >= 1
    assert all(c.page_number == 2 for c in chunks)
    joined = " ".join(c.content for c in chunks).lower()
    assert "quadratic" in joined
    assert "trigonometry" not in joined
    assert "fundamental theorem" not in joined


def test_official_ncert_and_cbse_pdfs_extraction_regressions():
    curriculum_dir = Path(__file__).resolve().parents[1] / "data" / "curriculum" / "cbse_10_quadratics"
    ncert_pdf = curriculum_dir / "jemh104.pdf"
    cbse_pdf = curriculum_dir / "Maths_SecP1X_2026-27.pdf"
    if not (ncert_pdf.exists() and cbse_pdf.exists()):
        import pytest

        pytest.skip("Official NCERT/CBSE PDFs not present in curriculum directory.")

    extractions = {e.metadata.source_file: e for e in load_curriculum_directory(curriculum_dir)}
    ncert = extractions["jemh104.pdf"]
    cbse = extractions["Maths_SecP1X_2026-27.pdf"]

    # CBSE syllabus: ONLY page 4 extracted, ZERO other units or question-paper-design pages
    assert cbse.skipped_pages == [1, 2, 3, 5, 6, 7, 8, 9, 10]
    cbse_chunks = chunk_document(cbse)
    assert len(cbse_chunks) >= 1
    assert all(c.page_number == 4 for c in cbse_chunks)
    cbse_joined = " ".join(c.content for c in cbse_chunks)
    assert "QUADRATIC EQUATIONS" in cbse_joined
    for forbidden in ("TRIGONOMETRIC", "COORDINATE GEOMETRY", "QUESTION PAPER DESIGN", "PAIR OF LINEAR", "ARITHMETIC PROGRESSIONS"):
        assert forbidden not in cbse_joined.upper()

    # NCERT jemh104.pdf: blank page 11 excluded, raw_text preserved, key formulas recovered cleanly
    assert ncert.empty_pages == [11]
    assert ncert.formulas_reconstructed >= 60
    assert ncert.uncertain_formula_pages == []
    assert "Reprint 2026-27" in ncert.pages[9].raw_text

    p6_text = ncert.pages[5].text
    p7_text = ncert.pages[6].text
    p9_text = ncert.pages[8].text
    p10_text = ncert.pages[9].text
    assert "√(2/3)" in p6_text
    assert "√(b^2- 4ac))/(2a)" in p7_text or "√(b^2 - 4ac))/(2a)" in p7_text
    assert "1/3" in p9_text and "-b/(2a)" in p9_text
    assert "(-b ± √(b^2 - 4ac))/(2a), provided b^2 - 4ac ≥ 0." in p10_text

    # No legacy Adobe Symbol PUA glyphs should survive into indexed NCERT chunks
    ncert_chunks = chunk_document(ncert)
    assert all(c.page_number != 11 for c in ncert_chunks)
    for ch in ncert_chunks:
        assert not any(0xF000 <= ord(ch_char) <= 0xF0FF for ch_char in ch.content)
        assert ch.content.strip() != "QUADRATIC EQUATIONS\n47"



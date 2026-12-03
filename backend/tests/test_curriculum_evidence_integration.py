from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models import ConfirmedStepInput
from app.rag.schemas import CurriculumChunk, CurriculumRetrievalResult, RetrievalHit
from app.services import curriculum_evidence_service as ces
from app.services.reasoning_pipeline import run_reasoning_verification
from app.verifiers import MathematicalContext

client = TestClient(app)


def _has_official_index() -> bool:
    return (Path(__file__).resolve().parents[1] / "data" / "rag_index" / "index.faiss").exists()


def _quadratic_zero_product_payload() -> dict:
    return {
        "learner_id": "test-rag-integration",
        "question_text": "Solve (x - 2)(x - 3) = 6",
        "question_expression": "(x - 2)*(x - 3) = 6",
        "topic": "Factored quadratic equations",
        "target_variable": "x",
        "steps": [
            {"step_number": 1, "expression": "x - 2 = 6 or x - 3 = 6", "confirmed": True},
            {"step_number": 2, "expression": "x = 8 or x = 9", "confirmed": True},
        ],
    }


def test_correct_curriculum_evidence_and_provenance_attached_to_quadratic_diagnosis():
    if not _has_official_index():
        pytest.skip("Official persisted RAG index not built.")

    session_id = "test-rag-quad-001"
    resp = client.post(f"/api/sessions/{session_id}/verify", json=_quadratic_zero_product_payload())
    assert resp.status_code == 200
    body = resp.json()

    # SymPy verdict preserved
    assert body["all_steps_valid"] is False
    assert body["first_incorrect_step"] == 1
    assert body["first_error_category"] == "zero_product_misconception"

    # Curriculum evidence bundle attached to both verification report and investigation
    ev = body["curriculum_evidence"]
    assert ev is not None
    assert ev == body["investigation"]["curriculum_evidence"]
    assert ev["status"] == "available"
    assert ev["determines_correctness"] is False
    assert ev["target_board"] == "CBSE"
    assert ev["target_class_level"] == 10
    assert ev["target_chapter"] == "Quadratic Equations"
    assert ev["unavailable_reason"] is None
    assert len(ev["direct_evidence"]) >= 1

    # Verify exact source & page provenance on every direct evidence item
    for item in ev["direct_evidence"]:
        assert item["evidence_text"].strip() != ""
        assert item["source_organisation"] in ("NCERT", "CBSE")
        assert item["board"] == "CBSE"
        assert item["class_level"] == 10
        assert item["chapter"] == "Quadratic Equations"
        assert item["page_number"] >= 1
        assert item["chunk_type"] != "exercise"
        assert item["retrieval_score"] > 0
        assert item["matched_by"] in ("hybrid", "dense")
        assert item["source_title"] != ""

    # Primary evidence must come from NCERT factorisation / equating each factor to zero (p.10 or p.6)
    primary = ev["direct_evidence"][0]
    assert primary["source_file"] == "jemh104.pdf"
    assert primary["page_number"] in (6, 10)
    assert "equating each factor to zero" in primary["evidence_text"].lower()

    # Direct evidence vs StepWise explanation must be strictly separated
    expl = ev["stepwise_explanation"]
    assert expl is not None
    assert expl["epistemic_label"] == "stepwise_inference_from_curriculum_evidence"
    assert primary["chunk_id"] in expl["cited_chunk_ids"]
    assert f"p. {primary['page_number']}" in expl["summary"]
    assert "Step 1" in expl["application_to_student_step"]
    assert expl["evidence_scope_note"] is not None

    # Persisted hydration via GET /api/sessions/{id} preserves curriculum evidence
    detail = client.get(f"/api/sessions/{session_id}")
    assert detail.status_code == 200
    detail_body = detail.json()
    assert detail_body["verification"]["curriculum_evidence"]["status"] == "available"
    assert detail_body["investigation"]["curriculum_evidence"]["direct_evidence"][0]["page_number"] == primary["page_number"]


def test_irrelevant_linear_topic_does_not_leak_quadratic_evidence():
    if not _has_official_index():
        pytest.skip("Official persisted RAG index not built.")

    resp = client.post(
        "/api/sessions/test-rag-linear-001/verify",
        json={
            "learner_id": "test-rag-linear",
            "question_text": "Solve 3(x - 4) = 15",
            "question_expression": "3*(x - 4) = 15",
            "topic": "Distributive property",
            "target_variable": "x",
            "steps": [
                {"step_number": 1, "expression": "3*x - 4 = 15", "confirmed": True},
            ],
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["first_incorrect_step"] == 1
    assert body["first_error_category"] == "distribution_error"

    ev = body["curriculum_evidence"]
    assert ev is not None
    assert ev["status"] == "unavailable"
    assert ev["target_chapter"] == "Linear Equations"
    assert ev["direct_evidence"] == []
    assert ev["stepwise_explanation"] is None
    assert ev["unavailable_reason"] is not None


def test_irrelevant_and_low_similarity_hits_rejected_by_relevance_gate():
    ctx = MathematicalContext(
        topic="Factored quadratic equations",
        question_expression="(x - 2)*(x - 3) = 6",
        target_variable="x",
    )
    steps = [ConfirmedStepInput(step_number=1, expression="x - 2 = 6 or x - 3 = 6", confirmed=True)]
    report, _ = run_reasoning_verification("sess-rel-gate", "learner-1", ctx, steps)

    def _irrelevant_retriever(**kwargs):
        return CurriculumRetrievalResult(
            query=kwargs["query"],
            board="CBSE",
            class_level=10,
            chapter="Quadratic Equations",
            top_k=5,
            total_indexed_chunks=3,
            filtered_chunk_count=3,
            results=[
                # 1. Exercise list chunk (must be excluded)
                RetrievalHit(
                    chunk=CurriculumChunk(
                        chunk_id="chk-ex",
                        content="EXERCISE 4.2 Find the roots by factorisation: (i) x^2 - 3x - 10 = 0",
                        source_title="NCERT Class X",
                        source_organisation="NCERT",
                        board="CBSE",
                        class_level=10,
                        chapter="Quadratic Equations",
                        topic="Factorisation and Zero-Product Property",
                        chunk_type="exercise",
                        page_number=7,
                        source_file="jemh104.pdf",
                    ),
                    rank=1,
                    rrf_score=0.032,
                    dense_score=0.72,
                    dense_rank=1,
                    bm25_score=5.0,
                    bm25_rank=1,
                    matched_by="hybrid",
                ),
                # 2. Pure historical paragraph (must be excluded)
                RetrievalHit(
                    chunk=CurriculumChunk(
                        chunk_id="chk-hist",
                        content="Many people believe that Babylonians were the first to solve quadratic equations.",
                        source_title="NCERT Class X",
                        source_organisation="NCERT",
                        board="CBSE",
                        class_level=10,
                        chapter="Quadratic Equations",
                        topic="Quadratic Equations",
                        chunk_type="theorem_or_property",
                        page_number=1,
                        source_file="jemh104.pdf",
                    ),
                    rank=2,
                    rrf_score=0.030,
                    dense_score=0.61,
                    dense_rank=2,
                    bm25_score=3.0,
                    bm25_rank=2,
                    matched_by="hybrid",
                ),
                # 3. Low semantic similarity hit (must be excluded)
                RetrievalHit(
                    chunk=CurriculumChunk(
                        chunk_id="chk-low",
                        content="Factorising ax^2 + bx + c into linear factors.",
                        source_title="NCERT Class X",
                        source_organisation="NCERT",
                        board="CBSE",
                        class_level=10,
                        chapter="Quadratic Equations",
                        topic="Factorisation and Zero-Product Property",
                        chunk_type="theorem_or_property",
                        page_number=6,
                        source_file="jemh104.pdf",
                    ),
                    rank=3,
                    rrf_score=0.028,
                    dense_score=0.14,
                    dense_rank=3,
                    bm25_score=2.0,
                    bm25_rank=3,
                    matched_by="hybrid",
                ),
            ],
        )

    bundle = ces.retrieve_diagnosis_curriculum_evidence(report, retriever_fn=_irrelevant_retriever)
    assert bundle is not None
    assert bundle.status == "unavailable"
    assert bundle.direct_evidence == []
    assert bundle.stepwise_explanation is None
    assert bundle.unavailable_reason is not None


def test_empty_retrieval_and_non_error_sessions_handled_safely():
    ctx = MathematicalContext(
        topic="Factored quadratic equations",
        question_expression="(x - 2)*(x - 3) = 6",
        target_variable="x",
    )
    bad_steps = [ConfirmedStepInput(step_number=1, expression="x - 2 = 6 or x - 3 = 6", confirmed=True)]
    report, _ = run_reasoning_verification("sess-empty-rag", "learner-1", ctx, bad_steps)

    def _empty_retriever(**kwargs):
        return CurriculumRetrievalResult(
            query=kwargs["query"],
            board="CBSE",
            class_level=10,
            chapter="Quadratic Equations",
            top_k=5,
            total_indexed_chunks=0,
            filtered_chunk_count=0,
            results=[],
            warnings=["Curriculum RAG index is empty."],
        )

    bundle = ces.retrieve_diagnosis_curriculum_evidence(report, retriever_fn=_empty_retriever)
    assert bundle is not None
    assert bundle.status == "unavailable"
    assert bundle.direct_evidence == []
    assert bundle.stepwise_explanation is None
    assert "empty" in (bundle.unavailable_reason or "").lower()

    # Valid solution (no first incorrect step) must NOT trigger curriculum retrieval
    valid_steps = [
        ConfirmedStepInput(step_number=1, expression="x^2 - 5*x + 6 = 6", confirmed=True),
        ConfirmedStepInput(step_number=2, expression="x^2 - 5*x = 0", confirmed=True),
        ConfirmedStepInput(step_number=3, expression="x = 0 or x = 5", confirmed=True),
    ]
    valid_report, _ = run_reasoning_verification("sess-valid-no-rag", "learner-1", ctx, valid_steps)
    assert valid_report.all_steps_valid is True
    assert valid_report.curriculum_evidence is None

    # Unsupported domain must NOT trigger curriculum retrieval
    trig_ctx = MathematicalContext(
        topic="Trigonometry",
        question_expression="sin(x) = 1/2",
        target_variable="x",
    )
    trig_steps = [ConfirmedStepInput(step_number=1, expression="x = 30", confirmed=True)]
    trig_report, _ = run_reasoning_verification("sess-unsup-no-rag", "learner-1", trig_ctx, trig_steps)
    assert trig_report.domain_supported is False
    assert trig_report.curriculum_evidence is None


def test_rag_failure_never_breaks_diagnosis_and_sympy_verdict_is_unchanged(monkeypatch):
    payload = _quadratic_zero_product_payload()

    # 1. Baseline with real RAG
    resp_ok = client.post("/api/sessions/test-rag-verdict-ok/verify", json=payload)
    assert resp_ok.status_code == 200
    body_ok = resp_ok.json()

    # 2. Empty RAG
    def _empty_rag(**kwargs):
        return CurriculumRetrievalResult(
            query=kwargs["query"],
            board=kwargs.get("board", "CBSE"),
            class_level=kwargs.get("class_level", 10),
            chapter=kwargs.get("chapter", "Quadratic Equations"),
            top_k=kwargs.get("top_k", 3),
            results=[],
            warnings=["Simulated empty index."],
        )

    monkeypatch.setattr(ces, "retrieve_curriculum_evidence", _empty_rag)
    # Also ensure default argument binding uses our monkeypatched function
    monkeypatch.setattr(
        "app.services.reasoning_pipeline.retrieve_diagnosis_curriculum_evidence",
        lambda rep: ces.retrieve_diagnosis_curriculum_evidence(rep, retriever_fn=_empty_rag),
    )
    resp_empty = client.post("/api/sessions/test-rag-verdict-empty/verify", json=payload)
    assert resp_empty.status_code == 200
    body_empty = resp_empty.json()
    assert body_empty["curriculum_evidence"]["status"] == "unavailable"
    assert body_empty["curriculum_evidence"]["direct_evidence"] == []
    assert body_empty["curriculum_evidence"]["stepwise_explanation"] is None

    # 3. Crashing RAG (must NOT break diagnosis flow)
    def _crashing_rag(**kwargs):
        raise RuntimeError("Simulated FAISS I/O crash")

    monkeypatch.setattr(
        "app.services.reasoning_pipeline.retrieve_diagnosis_curriculum_evidence",
        lambda rep: ces.retrieve_diagnosis_curriculum_evidence(rep, retriever_fn=_crashing_rag),
    )
    resp_err = client.post("/api/sessions/test-rag-verdict-err/verify", json=payload)
    assert resp_err.status_code == 200
    body_err = resp_err.json()
    assert body_err["curriculum_evidence"]["status"] == "unavailable"
    assert body_err["curriculum_evidence"]["direct_evidence"] == []
    assert body_err["curriculum_evidence"]["stepwise_explanation"] is None
    assert "internal error" in body_err["curriculum_evidence"]["unavailable_reason"].lower()

    # SymPy verdict, step results, coincidental correctness, hypotheses, and probe MUST be identical across all 3 runs
    for other in (body_empty, body_err):
        assert other["all_steps_valid"] == body_ok["all_steps_valid"]
        assert other["is_complete_solution"] == body_ok["is_complete_solution"]
        assert other["first_incorrect_step"] == body_ok["first_incorrect_step"]
        assert other["first_error_category"] == body_ok["first_error_category"]
        assert other["step_results"] == body_ok["step_results"]
        assert other["coincidental_correctness"] == body_ok["coincidental_correctness"]
        assert other["summary"] == body_ok["summary"]
        assert other["investigation"]["status"] == body_ok["investigation"]["status"]
        assert other["investigation"]["hypotheses"] == body_ok["investigation"]["hypotheses"]
        assert other["investigation"]["probe"] == body_ok["investigation"]["probe"]


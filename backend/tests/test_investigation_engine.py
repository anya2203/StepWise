import sqlite3
from pathlib import Path
from fastapi.testclient import TestClient

from app.config import settings
from app.database import init_db
from app.main import app
from app.models import ConfirmedStepInput
from app.services.hint_engine import generate_progressive_hint
from app.services.investigation_service import (
    build_investigation,
    evaluate_probe_response,
    verify_repaired_steps,
    verify_twin_transfer,
)
from app.services.math_verifier import verify_solution_steps


def _setup_isolated_db(tmp_path: Path) -> Path:
    db_file = tmp_path / "test_investigation.db"
    settings.stepwise_db_path = str(db_file)
    init_db(db_file)
    return db_file


def test_signature_quadratic_trace_coincidental_root_and_follow_through():
    """Signature problem: (x - 2)(x + 3) = 6 -> x - 2 = 6 OR x + 3 = 6 -> x = 8 OR x = 3."""
    steps = [
        ConfirmedStepInput(step_number=1, expression="(x - 2)(x + 3) = 6", ocr_confidence=0.98),
        ConfirmedStepInput(step_number=2, expression="x - 2 = 6 OR x + 3 = 6", ocr_confidence=0.95),
        ConfirmedStepInput(step_number=3, expression="x = 8 OR x = 3", ocr_confidence=0.97),
    ]
    report = verify_solution_steps(
        session_id="sig-1",
        learner_id="student-default",
        question_expression="(x - 2)*(x + 3) = 6",
        topic="Factored quadratic equations",
        target_variable="x",
        steps=steps,
    )
    assert report.all_steps_valid is False
    assert report.first_incorrect_step == 2
    assert report.first_error_category == "zero_product_misconception"

    # Thinking Trace states
    assert report.step_results[0].status == "verified"
    assert report.step_results[1].status == "first_break"
    assert report.step_results[2].status == "consistent_follow_through"

    # Coincidental partial correctness: x = 3 matches true root {-4, 3}, x = 8 is extraneous, -4 missed
    assert report.coincidental_correctness.detected is True
    assert report.coincidental_correctness.kind == "partial"
    assert "3" in report.coincidental_correctness.matched_values
    assert "8" in report.coincidental_correctness.extraneous_values
    assert "-4" in report.coincidental_correctness.missing_values


def test_full_coincidental_correct_answer_through_invalid_reasoning():
    """Two cancelling mistakes reach the exact true answer x = 5 despite an invalid Step 2."""
    steps = [
        ConfirmedStepInput(step_number=1, expression="2x + 4 = 14"),
        ConfirmedStepInput(step_number=2, expression="2x = 18"),  # invalid break
        ConfirmedStepInput(step_number=3, expression="x = 5"),    # coincidental true root
    ]
    report = verify_solution_steps(
        session_id="coinc-full",
        learner_id="student-default",
        question_expression="2*x + 4 = 14",
        topic="Two-step equations",
        target_variable="x",
        steps=steps,
    )
    assert report.all_steps_valid is False
    assert report.first_incorrect_step == 2
    assert report.step_results[2].status == "not_yet_evaluated"
    assert report.coincidental_correctness.detected is True
    assert report.coincidental_correctness.kind == "full"
    assert report.coincidental_correctness.matched_values == ["5"]


def test_ocr_ambiguity_routes_to_needs_clarification_without_blaming_student():
    steps = [
        ConfirmedStepInput(step_number=1, expression="3(2x - 4) = 2x + 8", confirmed=True, ocr_confidence=0.96),
        ConfirmedStepInput(
            step_number=2,
            expression="6x - ? = 2x + 8",
            confirmed=True,
            ocr_confidence=0.45,
        ),
        ConfirmedStepInput(step_number=3, expression="4x = 20", confirmed=True, ocr_confidence=0.92),
    ]
    report = verify_solution_steps(
        session_id="ocr-ambig",
        learner_id="student-default",
        question_expression="3*(2*x - 4) = 2*x + 8",
        topic="Distributive property",
        target_variable="x",
        steps=steps,
    )
    assert report.first_incorrect_step is None
    assert report.step_results[0].status == "verified"
    assert report.step_results[1].status == "needs_clarification"
    assert report.step_results[2].status == "not_yet_evaluated"

    inv = build_investigation(report)
    assert inv.status == "needs_clarification"


def test_hypothesis_ranking_and_diagnostic_probe_rubric_outcomes():
    steps = [
        ConfirmedStepInput(step_number=1, expression="(x - 2)(x + 3) = 6", ocr_confidence=0.98),
        ConfirmedStepInput(step_number=2, expression="x - 2 = 6 OR x + 3 = 6", ocr_confidence=0.72),
        ConfirmedStepInput(step_number=3, expression="x = 8 OR x = 3", ocr_confidence=0.97),
    ]
    report = verify_solution_steps(
        session_id="hyp-test",
        learner_id="student-default",
        question_expression="(x - 2)*(x + 3) = 6",
        topic="Factored quadratic equations",
        target_variable="x",
        steps=steps,
    )
    inv = build_investigation(report)
    assert inv.status == "awaiting_probe"
    assert inv.probe is not None

    # Must include conceptual, slip, and OCR alternatives
    kinds = {h.kind for h in inv.hypotheses}
    assert {"conceptual", "slip", "ocr"}.issubset(kinds)
    assert inv.hypotheses[0].category == "zero_product_misconception"
    initial_zpp = inv.hypotheses[0].confidence

    # Outcome A: Student confirms misconception
    ev_concept = evaluate_probe_response(inv, report, "yes_must_equal_k", None)
    assert ev_concept.top_hypothesis.category == "zero_product_misconception"
    assert ev_concept.top_hypothesis.confidence > initial_zpp
    assert ev_concept.intervention.strategy == "concept_repair"

    # Outcome B: Student gives counterexample -> shifts to careless_slip
    ev_slip = evaluate_probe_response(inv, report, "no_counterexample", None)
    assert ev_slip.top_hypothesis.category == "careless_slip"
    assert ev_slip.intervention.strategy == "light_self_repair"

    # Outcome C: Student flags OCR misread -> shifts to ocr_misread
    ev_ocr = evaluate_probe_response(inv, report, "ocr_or_read_error", None)
    assert ev_ocr.top_hypothesis.category == "ocr_misread"
    assert ev_ocr.intervention.strategy == "ocr_transcript_review"


def test_repair_verification_and_twin_problem_transfer():
    steps = [
        ConfirmedStepInput(step_number=1, expression="(x - 2)(x + 3) = 6"),
        ConfirmedStepInput(step_number=2, expression="x - 2 = 6 OR x + 3 = 6"),
        ConfirmedStepInput(step_number=3, expression="x = 8 OR x = 3"),
    ]
    report = verify_solution_steps(
        session_id="rep-test",
        learner_id="student-default",
        question_expression="(x - 2)*(x + 3) = 6",
        topic="Factored quadratic equations",
        target_variable="x",
        steps=steps,
    )

    # Repeating the same broken step must fail SymPy repair
    bad_repair = verify_repaired_steps("rep-test", "student-default", report, ["x - 2 = 6 OR x + 3 = 6"])
    assert bad_repair.is_valid is False

    # Valid repaired quadratic equation -> passes SymPy & returns twin problem
    good_repair = verify_repaired_steps(
        "rep-test",
        "student-default",
        report,
        ["x^2 + x - 12 = 0", "(x + 4)(x - 3) = 0", "x = -4 OR x = 3"],
    )
    assert good_repair.is_valid is True
    assert good_repair.is_complete_solution is True
    assert good_repair.twin_problem is not None
    assert good_repair.twin_problem.twin_id == "twin-zero-product"

    # Twin problem: falling back into zero-product trap is caught
    twin_trap = verify_twin_transfer(
        "rep-test",
        "student-default",
        "twin-zero-product",
        ["x - 1 = 4 OR x + 2 = 4", "x = 5 OR x = 2"],
    )
    assert twin_trap.transfer_passed is False
    assert twin_trap.same_misconception_recurred is True

    # Twin problem: clean solution passes transfer
    twin_ok = verify_twin_transfer(
        "rep-test",
        "student-default",
        "twin-zero-product",
        ["x^2 + x - 6 = 0", "(x + 3)(x - 2) = 0", "x = -3, x = 2"],
    )
    assert twin_ok.transfer_passed is True
    assert twin_ok.same_misconception_recurred is False
    assert twin_ok.mastery_bonus > 0


def test_l1_hint_no_answer_leakage_on_signature_quadratic():
    steps = [
        ConfirmedStepInput(step_number=1, expression="(x - 2)(x + 3) = 6"),
        ConfirmedStepInput(step_number=2, expression="x - 2 = 6 OR x + 3 = 6"),
        ConfirmedStepInput(step_number=3, expression="x = 8 OR x = 3"),
    ]
    report = verify_solution_steps(
        session_id="leak-test",
        learner_id="student-default",
        question_expression="(x - 2)*(x + 3) = 6",
        topic="Factored quadratic equations",
        target_variable="x",
        steps=steps,
    )
    prev_key = settings.gemini_api_key
    settings.gemini_api_key = ""
    try:
        h1 = generate_progressive_hint(report, level=1, persona="Steady Builder")
    finally:
        settings.gemini_api_key = prev_key

    combined = f"{h1.hint_text} {h1.guiding_question}".lower()
    assert "-4" not in combined
    assert "x = -4" not in combined
    assert "x = 3" not in combined
    assert h1.does_not_reveal_solution is True


def test_full_signature_api_and_sqlite_persistence(tmp_path: Path):
    db_file = _setup_isolated_db(tmp_path)
    with TestClient(app) as client:
        # 1. Start Signature Demo
        start = client.post("/api/demos/start", json={"scenario": "signature_zero_product"})
        assert start.status_code == 200
        data = start.json()
        sid = data["session_id"]
        lid = data["learner_id"]
        ext = data["extraction"]

        # 2. Verify Thinking Trace
        ver = client.post(
            f"/api/sessions/{sid}/verify",
            json={
                "learner_id": lid,
                "question_text": ext["question_text"],
                "question_expression": ext["question_expression"],
                "topic": ext["topic"],
                "target_variable": ext["target_variable"],
                "steps": [
                    {
                        "step_number": s["step_number"],
                        "expression": s["normalized_expression"],
                        "confirmed": True,
                        "ocr_confidence": s["confidence"],
                    }
                    for s in ext["steps"]
                ],
            },
        )
        assert ver.status_code == 200
        vbody = ver.json()
        assert vbody["first_incorrect_step"] == 2
        assert vbody["first_error_category"] == "zero_product_misconception"
        assert vbody["coincidental_correctness"]["detected"] is True
        assert vbody["investigation"]["status"] == "awaiting_probe"

        # 3. Submit Diagnostic Probe
        probe = client.post(
            f"/api/investigations/{sid}/probe",
            json={"learner_id": lid, "selected_option_id": "yes_must_equal_k"},
        )
        assert probe.status_code == 200
        assert probe.json()["intervention"]["strategy"] == "concept_repair"

        # 4. Submit Student Rewrite Repair
        repair = client.post(
            f"/api/investigations/{sid}/repair",
            json={
                "learner_id": lid,
                "rewritten_steps": ["x^2 + x - 12 = 0", "(x + 4)(x - 3) = 0", "x = -4 OR x = 3"],
            },
        )
        assert repair.status_code == 200
        rbody = repair.json()
        assert rbody["is_valid"] is True
        twin_id = rbody["twin_problem"]["twin_id"]

        # 5. Solve Twin Problem for Transfer
        twin = client.post(
            f"/api/investigations/{sid}/twin-check",
            json={
                "learner_id": lid,
                "twin_id": twin_id,
                "student_steps": ["x^2 + x - 6 = 0", "(x + 3)(x - 2) = 0", "x = -3, x = 2"],
            },
        )
        assert twin.status_code == 200
        assert twin.json()["transfer_passed"] is True

        # 6. Verify real SQLite persistence across tables
        conn = sqlite3.connect(str(db_file))
        inv_row = conn.execute(
            "SELECT status, repair_verified, transfer_verified FROM investigations WHERE session_id = ?",
            (sid,),
        ).fetchone()
        assert inv_row == ("transfer_verified", 1, 1)
        tm_row = conn.execute(
            "SELECT mastery_score, attempts, solved_count FROM topic_mastery WHERE learner_id = ? AND topic = ?",
            (lid, "Factored quadratic equations"),
        ).fetchone()
        assert tm_row is not None and tm_row[0] > 0 and tm_row[2] >= 1
        misc_row = conn.execute(
            "SELECT count FROM misconceptions WHERE learner_id = ? AND category = ?",
            (lid, "zero_product_misconception"),
        ).fetchone()
        assert misc_row is not None and misc_row[0] >= 1
        conn.close()


from __future__ import annotations

import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import settings
from app.database import init_db
from app.main import app
from app.services.investigation_service import (
    get_twin_problem_for_misconception,
    verify_twin_transfer,
)
from app.services.mastery_service import award_transfer_mastery_bonus_once
from app.verifiers import MathematicalContext, default_verifier_registry


def _setup_isolated_db(tmp_path: Path) -> Path:
    db_file = tmp_path / "transfer_test.db"
    settings.stepwise_db_path = str(db_file)
    init_db(db_file)
    return db_file


def _verify_probe_repair_quadratic(
    client: TestClient,
    session_id: str,
    learner_id: str,
    question_expr: str,
    broken_steps: list[dict],
    repaired_steps: list[str],
) -> tuple[dict, dict]:
    ver = client.post(
        f"/api/sessions/{session_id}/verify",
        json={
            "learner_id": learner_id,
            "question_text": f"Solve {question_expr}",
            "question_expression": question_expr,
            "topic": "Factored quadratic equations",
            "target_variable": "x",
            "steps": broken_steps,
        },
    )
    assert ver.status_code == 200, ver.text
    vbody = ver.json()

    probe = client.post(
        f"/api/investigations/{session_id}/probe",
        json={"learner_id": learner_id, "selected_option_id": "unsure_rule"},
    )
    assert probe.status_code == 200, probe.text

    repair = client.post(
        f"/api/investigations/{session_id}/repair",
        json={"learner_id": learner_id, "rewritten_steps": repaired_steps},
    )
    assert repair.status_code == 200, repair.text
    return vbody, repair.json()


def test_quadratic_factoring_error_generates_and_verifies_quadratic_twin(tmp_path: Path):
    _setup_isolated_db(tmp_path)
    with TestClient(app) as client:
        vbody, rbody = _verify_probe_repair_quadratic(
            client,
            session_id="q-fact-1",
            learner_id="student-default",
            question_expr="(x - 2)*(x + 3) = 6",
            broken_steps=[
                {"step_number": 1, "expression": "x^2 + x - 12 = 0", "confirmed": True},
                {"step_number": 2, "expression": "(x + 6)*(x - 2) = 0", "confirmed": True},
            ],
            repaired_steps=["(x + 4)*(x - 3) = 0", "x = -4 OR x = 3"],
        )
        assert vbody["first_error_category"] == "factoring_error"
        assert rbody["is_valid"] is True
        twin = rbody["twin_problem"]
        assert twin is not None
        assert twin["topic"] == "Factored quadratic equations"
        assert twin["misconception_category"] == "factoring_error"
        assert twin["equation_expression"] != "3*x + 8 = 23"

        twin_res = client.post(
            "/api/investigations/q-fact-1/twin-check",
            json={
                "learner_id": "student-default",
                "twin_id": twin["twin_id"],
                "student_steps": ["(x - 2)*(x - 3) = 0", "x = 2, x = 3"],
            },
        )
        assert twin_res.status_code == 200, twin_res.text
        tbody = twin_res.json()
        assert tbody["transfer_passed"] is True
        assert tbody["mastery_bonus"] == 8


def test_quadratic_formula_error_generates_supported_quadratic_twin():
    twin = get_twin_problem_for_misconception(
        "quadratic_formula_error",
        topic="Factored quadratic equations",
        original_expression="(x - 2)*(x + 3) = 6",
    )
    assert twin.topic == "Factored quadratic equations"
    assert twin.misconception_category == "quadratic_formula_error"
    assert twin.equation_expression != "3*x + 8 = 23"

    ctx = MathematicalContext(
        topic=twin.topic,
        question_expression=twin.equation_expression,
        target_variable=twin.target_variable,
    )
    verifier = default_verifier_registry.resolve(ctx)
    assert verifier.verifier_id == "sympy-factored-quadratic-v1"

    ok = verify_twin_transfer(
        session_id="qf-unit",
        learner_id="student-default",
        twin_id=twin.twin_id,
        student_steps=["(2*x - 1)*(x - 2) = 0", "x = 1/2, x = 2"],
        twin_problem=twin,
    )
    assert ok.transfer_passed is True
    assert ok.mastery_bonus == 8


def test_quadratic_sign_algebraic_mismatch_and_arithmetic_never_fallback_to_linear():
    categories = [
        "sign_error",
        "algebraic_mismatch",
        "arithmetic_error",
        "distribution_error",
        "transposition_error",
    ]
    for cat in categories:
        twin = get_twin_problem_for_misconception(
            cat,  # type: ignore[arg-type]
            topic="Factored quadratic equations",
            original_expression="(x - 2)*(x + 3) = 6",
        )
        assert twin.topic == "Factored quadratic equations", f"{cat} fell back to {twin.topic}"
        assert twin.misconception_category == cat
        assert twin.equation_expression != "3*x + 8 = 23"

        ctx = MathematicalContext(
            topic=twin.topic,
            question_expression=twin.equation_expression,
            target_variable=twin.target_variable,
        )
        verifier = default_verifier_registry.resolve(ctx)
        assert verifier.verifier_id == "sympy-factored-quadratic-v1"


def test_transfer_equation_differs_from_original_equation():
    zpp_twin = get_twin_problem_for_misconception(
        "zero_product_misconception",
        topic="Factored quadratic equations",
        original_expression="(x - 1)*(x + 2) = 4",
    )
    assert zpp_twin.equation_expression != "(x - 1)*(x + 2) = 4"
    assert zpp_twin.twin_id == "twin-zero-product-alt"
    assert zpp_twin.topic == "Factored quadratic equations"

    fact_twin = get_twin_problem_for_misconception(
        "factoring_error",
        topic="Factored quadratic equations",
        original_expression="x^2 - 5*x + 6 = 0",
    )
    assert fact_twin.equation_expression != "x^2 - 5*x + 6 = 0"
    assert fact_twin.twin_id == "twin-quadratic-factoring-alt"


def test_mismatched_twin_id_is_rejected(tmp_path: Path):
    _setup_isolated_db(tmp_path)
    with TestClient(app) as client:
        _vbody, rbody = _verify_probe_repair_quadratic(
            client,
            session_id="q-mismatch-1",
            learner_id="student-default",
            question_expr="(x - 2)*(x + 3) = 6",
            broken_steps=[
                {"step_number": 1, "expression": "(x - 2)*(x + 3) = 6", "confirmed": True},
                {"step_number": 2, "expression": "x - 2 = 6 OR x + 3 = 6", "confirmed": True},
            ],
            repaired_steps=["x^2 + x - 12 = 0", "(x + 4)*(x - 3) = 0", "x = -4, x = 3"],
        )
        assert rbody["twin_problem"]["twin_id"] == "twin-zero-product"

        # Attempting to submit the linear twin against a quadratic session must be rejected
        bad = client.post(
            "/api/investigations/q-mismatch-1/twin-check",
            json={
                "learner_id": "student-default",
                "twin_id": "twin-linear-general",
                "student_steps": ["3*x = 15", "x = 5"],
            },
        )
        assert bad.status_code == 400
        assert "does not match" in bad.json()["detail"].lower()


def test_transfer_before_verified_repair_is_rejected(tmp_path: Path):
    _setup_isolated_db(tmp_path)
    with TestClient(app) as client:
        ver = client.post(
            "/api/sessions/q-pre-repair/verify",
            json={
                "learner_id": "student-default",
                "question_text": "Solve (x - 2)(x + 3) = 6",
                "question_expression": "(x - 2)*(x + 3) = 6",
                "topic": "Factored quadratic equations",
                "target_variable": "x",
                "steps": [
                    {"step_number": 1, "expression": "(x - 2)*(x + 3) = 6", "confirmed": True},
                    {"step_number": 2, "expression": "x - 2 = 6 OR x + 3 = 6", "confirmed": True},
                ],
            },
        )
        assert ver.status_code == 200

        early = client.post(
            "/api/investigations/q-pre-repair/twin-check",
            json={
                "learner_id": "student-default",
                "twin_id": "twin-zero-product",
                "student_steps": ["x^2 + x - 6 = 0", "(x + 3)*(x - 2) = 0", "x = -3, x = 2"],
            },
        )
        assert early.status_code == 400
        assert "repair" in early.json()["detail"].lower()


def test_repeated_transfer_and_different_twin_ids_cannot_earn_multiple_bonuses(tmp_path: Path):
    db_file = _setup_isolated_db(tmp_path)
    with TestClient(app) as client:
        _vbody, rbody = _verify_probe_repair_quadratic(
            client,
            session_id="q-idem-1",
            learner_id="student-default",
            question_expr="(x - 2)*(x + 3) = 6",
            broken_steps=[
                {"step_number": 1, "expression": "(x - 2)*(x + 3) = 6", "confirmed": True},
                {"step_number": 2, "expression": "x - 2 = 6 OR x + 3 = 6", "confirmed": True},
            ],
            repaired_steps=["x^2 + x - 12 = 0", "(x + 4)*(x - 3) = 0", "x = -4, x = 3"],
        )
        twin_id = rbody["twin_problem"]["twin_id"]

        t1 = client.post(
            "/api/investigations/q-idem-1/twin-check",
            json={
                "learner_id": "student-default",
                "twin_id": twin_id,
                "student_steps": ["x^2 + x - 6 = 0", "(x + 3)*(x - 2) = 0", "x = -3, x = 2"],
            },
        ).json()
        assert t1["transfer_passed"] is True
        assert t1["mastery_bonus"] == 8
        mastery_after_first = t1["updated_topic_mastery"]

        # Second identical transfer submission earns 0 bonus
        t2 = client.post(
            "/api/investigations/q-idem-1/twin-check",
            json={
                "learner_id": "student-default",
                "twin_id": twin_id,
                "student_steps": ["x^2 + x - 6 = 0", "(x + 3)*(x - 2) = 0", "x = -3, x = 2"],
            },
        ).json()
        assert t2["transfer_passed"] is True
        assert t2["mastery_bonus"] == 0

        # Direct call to atomic bonus helper on same session also refuses a second award
        awarded_again, score_again = award_transfer_mastery_bonus_once(
            session_id="q-idem-1",
            learner_id="student-default",
            topic="Factored quadratic equations",
            bonus=8,
            db_path=db_file,
        )
        assert awarded_again is False
        assert score_again is None

        conn = sqlite3.connect(str(db_file))
        row = conn.execute(
            "SELECT mastery_score FROM topic_mastery WHERE learner_id = ? AND topic = ?",
            ("student-default", "Factored quadratic equations"),
        ).fetchone()
        conn.close()
        assert row is not None and row[0] == mastery_after_first


def test_transfer_mastery_credits_original_session_learner_and_topic(tmp_path: Path):
    db_file = _setup_isolated_db(tmp_path)
    with TestClient(app) as client:
        _vbody, rbody = _verify_probe_repair_quadratic(
            client,
            session_id="q-owner-1",
            learner_id="demo-signature-quadratic",
            question_expr="(x - 2)*(x + 3) = 6",
            broken_steps=[
                {"step_number": 1, "expression": "(x - 2)*(x + 3) = 6", "confirmed": True},
                {"step_number": 2, "expression": "x - 2 = 6 OR x + 3 = 6", "confirmed": True},
            ],
            repaired_steps=["x^2 + x - 12 = 0", "(x + 4)*(x - 3) = 0", "x = -4, x = 3"],
        )
        twin_id = rbody["twin_problem"]["twin_id"]

        # Even if client sends student-default, backend attributes bonus to demo-signature-quadratic
        res = client.post(
            "/api/investigations/q-owner-1/twin-check",
            json={
                "learner_id": "student-default",
                "twin_id": twin_id,
                "student_steps": ["x^2 + x - 6 = 0", "(x + 3)*(x - 2) = 0", "x = -3, x = 2"],
            },
        ).json()
        assert res["transfer_passed"] is True
        assert res["mastery_bonus"] == 8

        conn = sqlite3.connect(str(db_file))
        student_row = conn.execute(
            "SELECT mastery_score FROM topic_mastery WHERE learner_id = 'student-default'"
        ).fetchone()
        demo_row = conn.execute(
            "SELECT mastery_score FROM topic_mastery WHERE learner_id = 'demo-signature-quadratic' AND topic = 'Factored quadratic equations'"
        ).fetchone()
        conn.close()
        assert student_row is None
        assert demo_row is not None and demo_row[0] == res["updated_topic_mastery"]


def test_recurrence_detection_for_quadratic_misconception_categories():
    # 1. Factoring error recurrence
    fact_twin = get_twin_problem_for_misconception(
        "factoring_error",
        topic="Factored quadratic equations",
        original_expression="(x - 2)*(x + 3) = 6",
    )
    fact_recur = verify_twin_transfer(
        session_id="rec-fact",
        learner_id="student-default",
        twin_id=fact_twin.twin_id,
        student_steps=["(x - 1)*(x - 6) = 0"],
        twin_problem=fact_twin,
    )
    assert fact_recur.transfer_passed is False
    assert fact_recur.detected_category == "factoring_error"
    assert fact_recur.same_misconception_recurred is True

    # 2. Quadratic formula error recurrence
    qf_twin = get_twin_problem_for_misconception(
        "quadratic_formula_error",
        topic="Factored quadratic equations",
        original_expression="(x - 2)*(x + 3) = 6",
    )
    qf_recur = verify_twin_transfer(
        session_id="rec-qf",
        learner_id="student-default",
        twin_id=qf_twin.twin_id,
        student_steps=["x = (5 + sqrt(41))/4 OR x = (5 - sqrt(41))/4"],
        twin_problem=qf_twin,
    )
    assert qf_recur.transfer_passed is False
    assert qf_recur.detected_category == "quadratic_formula_error"
    assert qf_recur.same_misconception_recurred is True


def test_existing_linear_transfer_scenarios_remain_intact(tmp_path: Path):
    _setup_isolated_db(tmp_path)
    dist_twin = get_twin_problem_for_misconception("distribution_error", topic="Distributive property")
    assert dist_twin.topic == "Distributive property"
    assert dist_twin.equation_expression == "2*(3*x - 5) = 2*x + 6"

    trans_twin = get_twin_problem_for_misconception("transposition_error", topic="Variables on both sides")
    assert trans_twin.topic == "Variables on both sides"
    assert trans_twin.equation_expression == "5*x - 4 = 2*x + 11"

    sign_twin = get_twin_problem_for_misconception("sign_error", topic="Two-step equations")
    assert sign_twin.topic == "Two-step equations"
    assert sign_twin.equation_expression == "7 - 2*(x - 3) = 9"

    arith_twin = get_twin_problem_for_misconception("arithmetic_error", topic="Two-step equations")
    assert arith_twin.topic == "Two-step equations"
    assert arith_twin.equation_expression == "3*x + 8 = 23"

    ok = verify_twin_transfer(
        session_id="lin-ok",
        learner_id="student-default",
        twin_id=arith_twin.twin_id,
        student_steps=["3*x = 15", "x = 5"],
        twin_problem=arith_twin,
    )
    assert ok.transfer_passed is True


def test_completed_transfer_persists_in_session_detail_for_refresh(tmp_path: Path):
    _setup_isolated_db(tmp_path)
    with TestClient(app) as client:
        _vbody, rbody = _verify_probe_repair_quadratic(
            client,
            session_id="q-refresh-1",
            learner_id="student-default",
            question_expr="(x - 2)*(x + 3) = 6",
            broken_steps=[
                {"step_number": 1, "expression": "(x - 2)*(x + 3) = 6", "confirmed": True},
                {"step_number": 2, "expression": "x - 2 = 6 OR x + 3 = 6", "confirmed": True},
            ],
            repaired_steps=["x^2 + x - 12 = 0", "(x + 4)*(x - 3) = 0", "x = -4, x = 3"],
        )
        twin_id = rbody["twin_problem"]["twin_id"]

        res = client.post(
            "/api/investigations/q-refresh-1/twin-check",
            json={
                "learner_id": "student-default",
                "twin_id": twin_id,
                "student_steps": ["x^2 + x - 6 = 0", "(x + 3)*(x - 2) = 0", "x = -3, x = 2"],
            },
        )
        assert res.status_code == 200
        assert res.json()["transfer_passed"] is True

        # Simulate browser refresh hydration via GET /api/sessions/{session_id}
        detail = client.get("/api/sessions/q-refresh-1")
        assert detail.status_code == 200
        inv = detail.json()["investigation"]
        assert inv is not None
        assert inv["status"] == "transfer_verified"
        assert inv["repair_verified"] is True
        assert inv["transfer_verified"] is True
        assert inv["twin_problem"] is not None
        assert inv["twin_problem"]["twin_id"] == twin_id


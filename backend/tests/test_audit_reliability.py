from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.config import settings
from app.database import init_db
from app.main import app
from app.models import ConfirmedStepInput, HintResponse
from app.services import hint_engine
from app.services.hint_engine import _contains_answer_leak, generate_progressive_hint
from app.services.investigation_service import evaluate_probe_response
from app.services.reasoning_pipeline import run_reasoning_verification
from app.verifiers import MathematicalContext


def _setup_isolated_db(tmp_path: Path) -> Path:
    db_file = tmp_path / "audit_reliability.db"
    settings.stepwise_db_path = str(db_file)
    init_db(db_file)
    return db_file


# ---------------------------------------------------------------------------
# Test Group 1: Dynamic probe generation on custom non-sample equations
# ---------------------------------------------------------------------------
def test_group1_dynamic_probes_reference_custom_equations_not_hardcoded_samples():
    # Custom distributive equation: 5(x - 2) = 15 (NOT 3(2x - 4))
    ctx_dist = MathematicalContext(topic="Distributive property", question_expression="5*(x - 2) = 15")
    rep_dist, _ = run_reasoning_verification(
        "dyn-dist",
        "student-default",
        ctx_dist,
        [
            ConfirmedStepInput(step_number=1, expression="5*(x - 2) = 15"),
            ConfirmedStepInput(step_number=2, expression="5*x - 2 = 15"),
        ],
    )
    assert rep_dist.investigation is not None and rep_dist.investigation.probe is not None
    p_dist = rep_dist.investigation.probe
    combined_dist = f"{p_dist.question} {p_dist.context_note} " + " ".join(o.label for o in p_dist.options)
    assert "5(x - 2)" in combined_dist or "5*(x - 2)" in combined_dist
    assert "3(2x" not in combined_dist
    assert "6x - 4" not in combined_dist

    # Custom zero-product equation: (x - 1)(x + 4) = 10 (NOT (x - 2)(x + 3) = 6)
    ctx_zpp = MathematicalContext(topic="Factored quadratic equations", question_expression="(x - 1)*(x + 4) = 10")
    rep_zpp, _ = run_reasoning_verification(
        "dyn-zpp",
        "student-default",
        ctx_zpp,
        [
            ConfirmedStepInput(step_number=1, expression="(x - 1)*(x + 4) = 10"),
            ConfirmedStepInput(step_number=2, expression="x - 1 = 10 OR x + 4 = 10"),
        ],
    )
    assert rep_zpp.investigation is not None and rep_zpp.investigation.probe is not None
    p_zpp = rep_zpp.investigation.probe
    combined_zpp = f"{p_zpp.question} {p_zpp.context_note} " + " ".join(o.label for o in p_zpp.options)
    assert "10" in combined_zpp
    assert "(x - 2)" not in combined_zpp and "(x − 2)" not in combined_zpp

    ev_zpp = evaluate_probe_response(rep_zpp.investigation, rep_zpp, "yes_must_equal_k", None)
    assert "10" in ev_zpp.intervention.message
    assert "(x - 2)" not in ev_zpp.intervention.rewrite_instruction

    # Custom transposition equation: 7x - 3 = 4x + 9 (NOT 4x - 7 = 2x + 5)
    ctx_tr = MathematicalContext(topic="Variables on both sides", question_expression="7*x - 3 = 4*x + 9")
    rep_tr, _ = run_reasoning_verification(
        "dyn-tr",
        "student-default",
        ctx_tr,
        [
            ConfirmedStepInput(step_number=1, expression="7*x - 3 = 4*x + 9"),
            ConfirmedStepInput(step_number=2, expression="7*x + 4*x = 9 + 3"),
        ],
    )
    assert rep_tr.investigation is not None and rep_tr.investigation.probe is not None
    p_tr = rep_tr.investigation.probe
    combined_tr = f"{p_tr.question} {p_tr.context_note}"
    assert "7*x - 3 = 4*x + 9" in combined_tr
    assert "4x - 7" not in combined_tr and "−7 or +2x" not in combined_tr


# ---------------------------------------------------------------------------
# Test Group 2: Confirmed low-confidence OCR deadlock recovery
# ---------------------------------------------------------------------------
def test_group2_low_confidence_ocr_uncertain_until_user_verifies_transcript():
    ctx = MathematicalContext(topic="Two-step equations", question_expression="3*x - 5 = 10")

    # Before student explicitly confirms/edits transcript -> uncertain, zero hypotheses
    unverified_rep, _ = run_reasoning_verification(
        "ocr-lock-1",
        "student-default",
        ctx,
        [
            ConfirmedStepInput(step_number=1, expression="3*x - 5 = 10", ocr_confidence=0.96),
            ConfirmedStepInput(
                step_number=2,
                expression="3*x = 5",
                confirmed=True,
                ocr_confidence=0.42,
                user_verified_transcript=False,
            ),
        ],
    )
    assert unverified_rep.step_results[1].status == "uncertain"
    assert unverified_rep.investigation is not None
    assert unverified_rep.investigation.status == "uncertain_evidence"
    assert unverified_rep.investigation.hypotheses == []

    # After student explicitly confirms/edits transcript -> proceeds cleanly to first_break + probe
    verified_rep, _ = run_reasoning_verification(
        "ocr-lock-2",
        "student-default",
        ctx,
        [
            ConfirmedStepInput(step_number=1, expression="3*x - 5 = 10", ocr_confidence=0.96),
            ConfirmedStepInput(
                step_number=2,
                expression="3*x = 5",
                confirmed=True,
                ocr_confidence=0.42,
                user_verified_transcript=True,
            ),
        ],
    )
    assert verified_rep.first_incorrect_step == 2
    assert verified_rep.step_results[1].status == "first_break"
    assert verified_rep.investigation is not None
    assert verified_rep.investigation.status == "awaiting_probe"
    assert len(verified_rep.investigation.hypotheses) >= 2


# ---------------------------------------------------------------------------
# Test Group 3: Multi-variable equation rejection as unsupported
# ---------------------------------------------------------------------------
def test_group3_multivariable_equations_rejected_as_unsupported(tmp_path: Path):
    _setup_isolated_db(tmp_path)
    with TestClient(app) as client:
        for sid, topic, expr in [
            ("mv-lin", "Two-step equations", "x + y = 5"),
            ("mv-quad", "Factored quadratic equations", "x^2 + y^2 = 25"),
        ]:
            res = client.post(
                f"/api/sessions/{sid}/verify",
                json={
                    "learner_id": "student-default",
                    "question_text": f"Solve {expr}",
                    "question_expression": expr,
                    "topic": topic,
                    "target_variable": "x",
                    "steps": [{"step_number": 1, "expression": expr, "confirmed": True}],
                },
            )
            assert res.status_code == 200
            body = res.json()
            assert body["domain_supported"] is False
            assert body["verifier_id"] == "unsupported-domain-fallback"
            assert body["step_results"][0]["status"] == "unsupported"
            assert body["investigation"]["status"] == "unsupported_domain"
            assert body["investigation"]["hypotheses"] == []
            assert body["mastery_delta"] == 0


# ---------------------------------------------------------------------------
# Test Group 4: Hint endpoint blocked on uncertain & needs_clarification
# ---------------------------------------------------------------------------
def test_group4_hints_blocked_on_uncertain_and_needs_clarification_sessions(tmp_path: Path):
    _setup_isolated_db(tmp_path)
    with TestClient(app) as client:
        # Uncertain session
        v_unc = client.post(
            "/api/sessions/hint-block-unc/verify",
            json={
                "learner_id": "student-default",
                "question_text": "Solve 3x - 5 = 10",
                "question_expression": "3*x - 5 = 10",
                "topic": "Two-step equations",
                "target_variable": "x",
                "steps": [
                    {"step_number": 1, "expression": "3*x - 5 = 10", "confirmed": True, "ocr_confidence": 0.96},
                    {"step_number": 2, "expression": "3*x = 5", "confirmed": True, "ocr_confidence": 0.40},
                ],
            },
        )
        assert v_unc.status_code == 200
        assert v_unc.json()["step_results"][1]["status"] == "uncertain"

        h_unc = client.post(
            "/api/hints",
            json={"session_id": "hint-block-unc", "learner_id": "student-default", "level": 1},
        )
        assert h_unc.status_code == 400

        # Needs-clarification session (ambiguous '?')
        v_clr = client.post(
            "/api/sessions/hint-block-clr/verify",
            json={
                "learner_id": "student-default",
                "question_text": "Solve 3x - 5 = 10",
                "question_expression": "3*x - 5 = 10",
                "topic": "Two-step equations",
                "target_variable": "x",
                "steps": [
                    {"step_number": 1, "expression": "3*x - 5 = 10", "confirmed": True},
                    {"step_number": 2, "expression": "3*x = ?", "confirmed": True},
                ],
            },
        )
        assert v_clr.status_code == 200
        assert v_clr.json()["step_results"][1]["status"] == "needs_clarification"

        h_clr = client.post(
            "/api/hints",
            json={"session_id": "hint-block-clr", "learner_id": "student-default", "level": 1},
        )
        assert h_clr.status_code == 400


# ---------------------------------------------------------------------------
# Test Group 5: Expanded L1/L2/L3 answer-leakage protection + fallback
# ---------------------------------------------------------------------------
def test_group5_expanded_answer_leakage_guard_across_l1_l2_l3():
    # Natural language and symbolic leaks caught
    assert _contains_answer_leak("So x = -4 is one root.", "(x - 2)*(x + 3) = 6", "x") is True
    assert _contains_answer_leak("You will find x is 6.", "4*x - 7 = 2*x + 5", "x") is True
    assert _contains_answer_leak("Then x equals 5.", "3*(2*x - 4) = 2*x + 8", "x") is True
    assert _contains_answer_leak("The final answer is 5.", "3*(2*x - 4) = 2*x + 8", "x") is True
    assert _contains_answer_leak("The roots are -4 and 3.", "(x - 2)*(x + 3) = 6", "x") is True
    assert _contains_answer_leak("Check whether the right side equals 0 first.", "(x - 2)*(x + 3) = 6", "x") is False

    # Mock leaky Gemini hint across ALL 3 levels (L1, L2, L3) -> must fall back to deterministic template
    ctx = MathematicalContext(topic="Distributive property", question_expression="3*(2*x - 4) = 2*x + 8")
    report, _ = run_reasoning_verification(
        "leak-all-levels",
        "student-default",
        ctx,
        [
            ConfirmedStepInput(step_number=1, expression="3*(2*x - 4) = 2*x + 8"),
            ConfirmedStepInput(step_number=2, expression="6*x - 4 = 2*x + 8"),
        ],
    )

    for lvl in (1, 2, 3):
        fake_leaky = HintResponse(
            session_id="leak-all-levels",
            step_number=2,
            level=lvl,  # type: ignore[arg-type]
            level_title=f"L{lvl}",
            hint_text="Multiply both terms and you'll see the solution is 5.",
            guiding_question="Can you verify x equals 5?",
            scaffold_prompt="6x - 12 = 2x + 8 -> x = 5" if lvl == 3 else None,
            source="gemini",
            learner_adaptation_note="test",
            does_not_reveal_solution=True,
        )
        with patch.object(hint_engine, "_generate_gemini_hint", return_value=fake_leaky):
            safe_hint = generate_progressive_hint(report, level=lvl, persona="Steady Builder")  # type: ignore[arg-type]
            assert safe_hint.source == "template_fallback"
            combined = f"{safe_hint.hint_text} {safe_hint.guiding_question} {safe_hint.scaffold_prompt or ''}"
            assert _contains_answer_leak(combined, report.question_expression, report.target_variable) is False


# ---------------------------------------------------------------------------
# Test Group 6: Two distinct error patterns full Verify -> Probe -> Repair -> Twin
# ---------------------------------------------------------------------------
def test_group6_two_distinct_error_patterns_end_to_end(tmp_path: Path):
    _setup_isolated_db(tmp_path)
    with TestClient(app) as client:
        # Pattern A: Zero-Product Property on (x - 2)(x + 3) = 6
        va = client.post(
            "/api/sessions/pat-a/verify",
            json={
                "learner_id": "student-default",
                "question_text": "Solve (x - 2)(x + 3) = 6",
                "question_expression": "(x - 2)*(x + 3) = 6",
                "topic": "Factored quadratic equations",
                "target_variable": "x",
                "steps": [
                    {"step_number": 1, "expression": "(x - 2)*(x + 3) = 6", "confirmed": True},
                    {"step_number": 2, "expression": "x - 2 = 6 OR x + 3 = 6", "confirmed": True},
                    {"step_number": 3, "expression": "x = 8 OR x = 3", "confirmed": True},
                ],
            },
        ).json()
        assert va["first_error_category"] == "zero_product_misconception"
        pa = client.post(
            "/api/investigations/pat-a/probe",
            json={"learner_id": "student-default", "selected_option_id": "yes_must_equal_k"},
        ).json()
        assert pa["student_response"]["selected_option_id"] == "yes_must_equal_k"
        ra = client.post(
            "/api/investigations/pat-a/repair",
            json={
                "learner_id": "student-default",
                "rewritten_steps": ["x^2 + x - 12 = 0", "(x + 4)(x - 3) = 0", "x = -4 OR x = 3"],
            },
        ).json()
        assert ra["is_valid"] is True
        ta = client.post(
            "/api/investigations/pat-a/twin-check",
            json={
                "learner_id": "student-default",
                "twin_id": ra["twin_problem"]["twin_id"],
                "student_steps": ["x^2 + x - 6 = 0", "(x + 3)(x - 2) = 0", "x = -3, x = 2"],
            },
        ).json()
        assert ta["transfer_passed"] is True

        # Pattern B: Distributive Property on 3(2x - 4) = 2x + 8
        vb = client.post(
            "/api/sessions/pat-b/verify",
            json={
                "learner_id": "student-default",
                "question_text": "Solve 3(2x - 4) = 2x + 8",
                "question_expression": "3*(2*x - 4) = 2*x + 8",
                "topic": "Distributive property",
                "target_variable": "x",
                "steps": [
                    {"step_number": 1, "expression": "3*(2*x - 4) = 2*x + 8", "confirmed": True},
                    {"step_number": 2, "expression": "6*x - 4 = 2*x + 8", "confirmed": True},
                    {"step_number": 3, "expression": "4*x = 12", "confirmed": True},
                    {"step_number": 4, "expression": "x = 3", "confirmed": True},
                ],
            },
        ).json()
        assert vb["first_error_category"] == "distribution_error"
        pb = client.post(
            "/api/investigations/pat-b/probe",
            json={"learner_id": "student-default", "selected_option_id": "only_first_term"},
        ).json()
        assert pb["student_response"]["selected_option_id"] == "only_first_term"
        rb = client.post(
            "/api/investigations/pat-b/repair",
            json={
                "learner_id": "student-default",
                "rewritten_steps": ["6*x - 12 = 2*x + 8", "4*x = 20", "x = 5"],
            },
        ).json()
        assert rb["is_valid"] is True
        tb = client.post(
            "/api/investigations/pat-b/twin-check",
            json={
                "learner_id": "student-default",
                "twin_id": rb["twin_problem"]["twin_id"],
                "student_steps": ["6*x - 10 = 2*x + 6", "4*x = 16", "x = 4"],
            },
        ).json()
        assert tb["transfer_passed"] is True


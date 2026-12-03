from pathlib import Path
from fastapi.testclient import TestClient

from app.config import settings
from app.database import init_db
from app.main import app
from app.models import ConfirmedStepInput
from app.services.hint_engine import _contains_answer_leak
from app.services.reasoning_pipeline import run_reasoning_verification
from app.verifiers import MathematicalContext, StepTransitionInput, default_verifier_registry


def _setup_isolated_db(tmp_path: Path) -> Path:
    db_file = tmp_path / "test_verifier_arch.db"
    settings.stepwise_db_path = str(db_file)
    init_db(db_file)
    return db_file


def test_registry_resolves_supported_and_unsupported_domains():
    linear_ctx = MathematicalContext(topic="Two-step equations", question_expression="3*x - 5 = 10")
    v_lin = default_verifier_registry.resolve(linear_ctx)
    assert v_lin.verifier_id == "sympy-linear-equations-v1"

    quad_ctx = MathematicalContext(topic="Factored quadratic equations", question_expression="(x - 2)*(x + 3) = 6")
    v_quad = default_verifier_registry.resolve(quad_ctx)
    assert v_quad.verifier_id == "sympy-factored-quadratic-v1"

    # Calculus / trig / cubic must resolve to UnsupportedDomainVerifier — never claim unsupported domains
    trig_ctx = MathematicalContext(topic="Trigonometry", question_expression="sin(x) + cos(x) = 1")
    v_trig = default_verifier_registry.resolve(trig_ctx)
    assert v_trig.verifier_id == "unsupported-domain-fallback"

    cubic_ctx = MathematicalContext(topic="Factored quadratic equations", question_expression="x^3 - 2*x = 0")
    v_cubic = default_verifier_registry.resolve(cubic_ctx)
    assert v_cubic.verifier_id == "unsupported-domain-fallback"

    complex_quad_ctx = MathematicalContext(topic="Factored quadratic equations", question_expression="x^2 + 1 = 0")
    v_complex = default_verifier_registry.resolve(complex_quad_ctx)
    assert v_complex.verifier_id == "unsupported-domain-fallback"


def test_unsupported_domain_never_fabricates_misconception_or_mastery(tmp_path: Path):
    _setup_isolated_db(tmp_path)
    with TestClient(app) as client:
        res = client.post(
            "/api/sessions/sess-unsup/verify",
            json={
                "learner_id": "student-default",
                "question_text": "Solve sin(x) = 1/2",
                "question_expression": "sin(x) = 1/2",
                "topic": "Trigonometry",
                "target_variable": "x",
                "steps": [{"step_number": 1, "expression": "x = 30", "confirmed": True}],
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert body["domain_supported"] is False
        assert body["verifier_id"] == "unsupported-domain-fallback"
        assert body["step_results"][0]["status"] == "unsupported"
        assert body["investigation"]["status"] == "unsupported_domain"
        assert body["investigation"]["hypotheses"] == []
        assert body["investigation"]["probe"] is None
        assert body["mastery_delta"] == 0

        # Probing an unsupported session must be rejected
        probe_res = client.post(
            "/api/investigations/sess-unsup/probe",
            json={"learner_id": "student-default", "selected_option_id": "any"},
        )
        assert probe_res.status_code == 400


def test_uncertain_evidence_never_fabricates_misconception():
    ctx = MathematicalContext(topic="Two-step equations", question_expression="3*x - 5 = 10")
    # Very low OCR confidence (0.42) on a step that mismatches must route to 'uncertain', not a misconception!
    steps = [
        ConfirmedStepInput(step_number=1, expression="3*x - 5 = 10", confirmed=True, ocr_confidence=0.96),
        ConfirmedStepInput(step_number=2, expression="3*x = 5", confirmed=True, ocr_confidence=0.42),
        ConfirmedStepInput(step_number=3, expression="x = 5/3", confirmed=True, ocr_confidence=0.90),
    ]
    report, _ = run_reasoning_verification("sess-uncertain", "student-default", ctx, steps)
    assert report.domain_supported is True
    assert report.first_incorrect_step is None
    assert report.step_results[0].status == "verified"
    assert report.step_results[1].status == "uncertain"
    assert report.step_results[1].verification_confidence < 0.5
    assert report.step_results[2].status == "not_yet_evaluated"
    assert report.investigation is not None
    assert report.investigation.status == "uncertain_evidence"
    assert report.investigation.hypotheses == []
    assert report.investigation.probe is None


def test_single_transition_verifier_interface_returns_structured_evidence():
    ctx = MathematicalContext(topic="Factored quadratic equations", question_expression="(x - 2)*(x + 3) = 6")
    verifier = default_verifier_registry.resolve(ctx)
    outcome = verifier.verify_transition(
        StepTransitionInput(
            step_number=2,
            raw_input="x - 2 = 6 OR x + 3 = 6",
            previous_step="(x - 2)*(x + 3) = 6",
            current_step="x - 2 = 6 OR x + 3 = 6",
            context=ctx,
        )
    )
    assert outcome.status == "first_break"
    assert outcome.error_category == "zero_product_misconception"
    assert len(outcome.evidence) >= 2
    assert outcome.confidence >= 0.9


def test_l1_answer_leakage_detector():
    assert _contains_answer_leak("Try solving carefully; you will get x = -4 soon.", "(x - 2)*(x + 3) = 6", "x") is True
    assert _contains_answer_leak("Check whether the right-hand side is zero before splitting factors.", "(x - 2)*(x + 3) = 6", "x") is False


def test_session_detail_and_verifiers_endpoints(tmp_path: Path):
    _setup_isolated_db(tmp_path)
    with TestClient(app) as client:
        v_list = client.get("/api/verifiers")
        assert v_list.status_code == 200
        ids = {v["verifier_id"] for v in v_list.json()}
        assert {"sympy-linear-equations-v1", "sympy-factored-quadratic-v1"}.issubset(ids)

        start = client.post("/api/demos/start", json={"scenario": "signature_zero_product"})
        sid = start.json()["session_id"]
        ext = start.json()["extraction"]

        client.post(
            f"/api/sessions/{sid}/verify",
            json={
                "learner_id": "student-default",
                "question_text": ext["question_text"],
                "question_expression": ext["question_expression"],
                "topic": ext["topic"],
                "target_variable": ext["target_variable"],
                "steps": [
                    {"step_number": s["step_number"], "expression": s["normalized_expression"], "confirmed": True, "ocr_confidence": s["confidence"]}
                    for s in ext["steps"]
                ],
            },
        )
        probe = client.post(
            f"/api/investigations/{sid}/probe",
            json={
                "learner_id": "student-default",
                "selected_option_id": "yes_must_equal_k",
                "free_text": "I thought each bracket equals 6",
            },
        )
        assert probe.status_code == 200
        assert probe.json()["student_response"]["selected_option_id"] == "yes_must_equal_k"
        assert probe.json()["student_response"]["selected_option_label"] is not None
        assert probe.json()["student_response"]["free_text"] == "I thought each bracket equals 6"

        detail = client.get(f"/api/sessions/{sid}")
        assert detail.status_code == 200
        dbody = detail.json()
        assert dbody["verification"]["verifier_id"] == "sympy-factored-quadratic-v1"
        assert dbody["investigation"]["student_response"]["free_text"] == "I thought each bracket equals 6"


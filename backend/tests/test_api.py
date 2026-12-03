from pathlib import Path
from fastapi.testclient import TestClient

from app.config import settings
from app.database import init_db
from app.main import app


def _setup_isolated_db(tmp_path: Path):
    db_file = tmp_path / "test_stepwise.db"
    settings.stepwise_db_path = str(db_file)
    init_db(db_file)


def test_unassessed_mastery_is_not_fabricated(tmp_path: Path):
    _setup_isolated_db(tmp_path)
    with TestClient(app) as client:
        res = client.get("/api/learners/student-default/progress")
        assert res.status_code == 200
        prog = res.json()
        assert prog["overall_mastery"] is None
        assert prog["total_sessions"] == 0
        assert prog["persona"] == "Not assessed"
        topic_names = [t["topic"] for t in prog["topics"]]
        assert topic_names == [
            "One-step equations",
            "Two-step equations",
            "Variables on both sides",
            "Distributive property",
            "Factored quadratic equations",
        ]
        for t in prog["topics"]:
            assert t["mastery_score"] is None
            assert t["status"] == "Not assessed"
            assert t["attempts"] == 0


def test_demos_use_neutral_sample_exercise_labels(tmp_path: Path):
    _setup_isolated_db(tmp_path)
    with TestClient(app) as client:
        demos = client.get("/api/demos")
        assert demos.status_code == 200
        body = demos.json()
        ids = {d["id"] for d in body}
        assert {"signature_zero_product", "quick_learner", "confused_learner"} == ids
        joined = str(body).lower()
        assert "saakshi" not in joined
        assert "rohan" not in joined


def test_upload_refuses_to_fake_ocr_without_gemini_key(tmp_path: Path):
    _setup_isolated_db(tmp_path)
    prev_key = settings.gemini_api_key
    settings.gemini_api_key = ""
    try:
        with TestClient(app) as client:
            res = client.post(
                "/api/sessions/upload",
                files={
                    "question_image": ("q.png", b"\x89PNG\r\n\x1a\nfakebytes", "image/png"),
                    "solution_image": ("s.png", b"\x89PNG\r\n\x1a\nfakebytes", "image/png"),
                },
                data={"learner_id": "student-default"},
            )
            assert res.status_code == 503
            assert "GEMINI_API_KEY" in res.json()["detail"]
    finally:
        settings.gemini_api_key = prev_key


def test_linear_sign_sample_end_to_end(tmp_path: Path):
    _setup_isolated_db(tmp_path)
    with TestClient(app) as client:
        start_res = client.post("/api/demos/start", json={"scenario": "quick_learner"})
        assert start_res.status_code == 200
        data = start_res.json()
        sid = data["session_id"]
        lid = data["learner_id"]
        ext = data["extraction"]

        v1 = client.post(
            f"/api/sessions/{sid}/verify",
            json={
                "learner_id": lid,
                "question_text": ext["question_text"],
                "question_expression": ext["question_expression"],
                "topic": ext["topic"],
                "target_variable": ext["target_variable"],
                "steps": [
                    {"step_number": s["step_number"], "expression": s["normalized_expression"], "confirmed": True}
                    for s in ext["steps"]
                ],
            },
        )
        assert v1.status_code == 200
        r1 = v1.json()
        assert r1["first_incorrect_step"] == 2
        initial_mastery = r1["updated_topic_mastery"]

        h1 = client.post("/api/hints", json={"session_id": sid, "learner_id": lid, "level": 1})
        assert h1.status_code == 200
        assert h1.json()["level"] == 1

        retry = client.post(
            "/api/demos/retry-corrected",
            json={"session_id": sid, "scenario": "quick_learner", "attempt_stage": "corrected"},
        )
        assert retry.status_code == 200
        r2 = retry.json()["report"]
        assert r2["all_steps_valid"] is True
        assert r2["is_complete_solution"] is True
        assert r2["updated_topic_mastery"] > initial_mastery


def test_distributive_sample_repeated_misconceptions_and_remediation(tmp_path: Path):
    _setup_isolated_db(tmp_path)
    with TestClient(app) as client:
        start_res = client.post("/api/demos/start", json={"scenario": "confused_learner"})
        assert start_res.status_code == 200
        data = start_res.json()
        sid = data["session_id"]
        lid = data["learner_id"]
        ext = data["extraction"]
        assert any(s["needs_confirmation"] for s in ext["steps"])

        # Attempt 1: distribution_error at Step 2
        v1 = client.post(
            f"/api/sessions/{sid}/verify",
            json={
                "learner_id": lid,
                "question_text": ext["question_text"],
                "question_expression": ext["question_expression"],
                "topic": ext["topic"],
                "target_variable": ext["target_variable"],
                "steps": [
                    {"step_number": s["step_number"], "expression": s["normalized_expression"], "confirmed": True}
                    for s in ext["steps"]
                ],
            },
        )
        assert v1.status_code == 200
        assert v1.json()["first_incorrect_step"] == 2
        assert v1.json()["first_error_category"] == "distribution_error"

        # Progressive hints L1 -> L2 -> L3
        for lvl in (1, 2, 3):
            h = client.post("/api/hints", json={"session_id": sid, "learner_id": lid, "level": lvl})
            assert h.status_code == 200
            if lvl == 3:
                assert h.json()["unlock_remediation"] is True

        # Fetch Concept Card & Bridge Questions
        rem = client.get(f"/api/remediation/{sid}")
        assert rem.status_code == 200
        rem_body = rem.json()
        assert rem_body["concept_card"]["misconception_category"] == "distribution_error"
        assert len(rem_body["bridge_questions"]) == 2

        # Solve Bridge Question 1 via SymPy
        b1 = client.post(
            f"/api/remediation/{sid}/check",
            json={"learner_id": lid, "question_id": "bridge-dist-1", "answer": "3x - 12"},
        )
        assert b1.status_code == 200
        assert b1.json()["is_correct"] is True

        # Attempt 2: second misconception (transposition_error at Step 3)
        a2 = client.post(
            "/api/demos/retry-corrected",
            json={"session_id": sid, "scenario": "confused_learner", "attempt_stage": "second_misconception"},
        )
        assert a2.status_code == 200
        r2 = a2.json()["report"]
        assert r2["all_steps_valid"] is False
        assert r2["first_incorrect_step"] == 3
        assert r2["first_error_category"] in ("transposition_error", "sign_error")

        # Attempt 3: clean corrected solution
        a3 = client.post(
            "/api/demos/retry-corrected",
            json={"session_id": sid, "scenario": "confused_learner", "attempt_stage": "corrected"},
        )
        assert a3.status_code == 200
        r3 = a3.json()["report"]
        assert r3["all_steps_valid"] is True
        assert r3["is_complete_solution"] is True

        # Mastery reflects real progress & multiple tracked misconceptions
        prog = client.get(f"/api/learners/{lid}/progress").json()
        assert prog["overall_mastery"] is not None
        assert len(prog["misconceptions"]) >= 2

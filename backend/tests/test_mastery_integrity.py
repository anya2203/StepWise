from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.config import settings
from app.database import init_db
from app.main import app


def _setup_isolated_db(tmp_path: Path) -> Path:
    db_file = tmp_path / "test_mastery_integrity.db"
    settings.stepwise_db_path = str(db_file)
    init_db(db_file)
    return db_file


def _topic_entry(progress: dict, topic: str) -> dict:
    return next(t for t in progress["topics"] if t["topic"] == topic)


def test_reverifying_same_session_three_times_does_not_inflate_mastery_or_attempts(tmp_path: Path):
    _setup_isolated_db(tmp_path)
    payload = {
        "learner_id": "student-default",
        "question_text": "Solve 2x + 5 = 13",
        "question_expression": "2*x + 5 = 13",
        "topic": "Two-step equations",
        "target_variable": "x",
        "steps": [
            {"step_number": 1, "expression": "2*x = 8", "confirmed": True},
            {"step_number": 2, "expression": "x = 4", "confirmed": True},
        ],
    }

    with TestClient(app) as client:
        r1 = client.post("/api/sessions/sess-idem-1/verify", json=payload).json()
        assert r1["all_steps_valid"] is True
        score_after_1 = r1["updated_topic_mastery"]

        # Re-verify the exact same session twice more (total 3 times)
        r2 = client.post("/api/sessions/sess-idem-1/verify", json={**payload, "is_retry": True}).json()
        r3 = client.post("/api/sessions/sess-idem-1/verify", json={**payload, "is_retry": True}).json()

        assert r2["mastery_delta"] == 0
        assert r3["mastery_delta"] == 0
        assert r2["updated_topic_mastery"] == score_after_1
        assert r3["updated_topic_mastery"] == score_after_1

        prog = client.get("/api/learners/student-default/progress").json()
        t = _topic_entry(prog, "Two-step equations")
        assert t["attempts"] == 1
        assert t["solved_count"] == 1
        assert t["first_try_count"] == 1
        assert t["mastery_score"] == score_after_1
        assert prog["total_sessions"] == 1
        assert prog["solved_sessions"] == 1


def test_repeating_same_failed_verification_does_not_inflate_misconception_counts(tmp_path: Path):
    _setup_isolated_db(tmp_path)
    failed_payload = {
        "learner_id": "student-default",
        "question_text": "Solve (x - 2)(x - 3) = 6",
        "question_expression": "(x - 2)*(x - 3) = 6",
        "topic": "Factored quadratic equations",
        "target_variable": "x",
        "steps": [
            {"step_number": 1, "expression": "x - 2 = 6 or x - 3 = 6", "confirmed": True},
        ],
    }

    with TestClient(app) as client:
        r1 = client.post("/api/sessions/sess-misc-1/verify", json=failed_payload).json()
        assert r1["first_error_category"] == "zero_product_misconception"
        score_after_1 = r1["updated_topic_mastery"]

        # Repeat exact same failed verification 3 more times on the same session
        for _ in range(3):
            rn = client.post(
                "/api/sessions/sess-misc-1/verify",
                json={**failed_payload, "is_retry": True},
            ).json()
            assert rn["mastery_delta"] == 0
            assert rn["updated_topic_mastery"] == score_after_1

        prog = client.get("/api/learners/student-default/progress").json()
        zp = next(m for m in prog["misconceptions"] if m["category"] == "zero_product_misconception")
        assert zp["count"] == 1
        t = _topic_entry(prog, "Factored quadratic equations")
        assert t["attempts"] == 1
        assert t["mastery_score"] == score_after_1


def test_repairing_same_session_twice_does_not_double_count_solved_problems(tmp_path: Path):
    _setup_isolated_db(tmp_path)
    with TestClient(app) as client:
        v = client.post(
            "/api/sessions/sess-rep-1/verify",
            json={
                "learner_id": "student-default",
                "question_text": "Solve (x - 2)(x - 3) = 6",
                "question_expression": "(x - 2)*(x - 3) = 6",
                "topic": "Factored quadratic equations",
                "target_variable": "x",
                "steps": [
                    {"step_number": 1, "expression": "x - 2 = 6 or x - 3 = 6", "confirmed": True},
                ],
            },
        )
        assert v.status_code == 200
        initial_score = v.json()["updated_topic_mastery"]

        repair_body = {
            "learner_id": "student-default",
            "rewritten_steps": [
                "x^2 - 5*x + 6 = 6",
                "x^2 - 5*x = 0",
                "x = 0 or x = 5",
            ],
        }
        rep1 = client.post("/api/investigations/sess-rep-1/repair", json=repair_body).json()
        assert rep1["is_valid"] is True
        assert rep1["is_complete_solution"] is True
        assert rep1["mastery_delta"] > 0
        assert rep1["updated_topic_mastery"] > initial_score
        score_after_repair = rep1["updated_topic_mastery"]

        # Repairing the same session a second time must be idempotent
        rep2 = client.post("/api/investigations/sess-rep-1/repair", json=repair_body).json()
        assert rep2["is_valid"] is True
        assert rep2["mastery_delta"] == 0
        assert rep2["updated_topic_mastery"] == score_after_repair

        prog = client.get("/api/learners/student-default/progress").json()
        t = _topic_entry(prog, "Factored quadratic equations")
        assert t["attempts"] == 1
        assert t["solved_count"] == 1
        assert prog["total_sessions"] == 1
        assert prog["solved_sessions"] == 1


def test_new_session_contributes_legitimate_new_attempt(tmp_path: Path):
    _setup_isolated_db(tmp_path)
    with TestClient(app) as client:
        for sid, expr, step1, step2 in [
            ("sess-new-1", "2*x + 4 = 10", "2*x = 6", "x = 3"),
            ("sess-new-2", "3*x + 6 = 15", "3*x = 9", "x = 3"),
        ]:
            r = client.post(
                f"/api/sessions/{sid}/verify",
                json={
                    "learner_id": "student-default",
                    "question_text": f"Solve {expr}",
                    "question_expression": expr,
                    "topic": "Two-step equations",
                    "target_variable": "x",
                    "steps": [
                        {"step_number": 1, "expression": step1, "confirmed": True},
                        {"step_number": 2, "expression": step2, "confirmed": True},
                    ],
                },
            )
            assert r.status_code == 200
            assert r.json()["all_steps_valid"] is True

        prog = client.get("/api/learners/student-default/progress").json()
        t = _topic_entry(prog, "Two-step equations")
        assert t["attempts"] == 2
        assert t["solved_count"] == 2
        assert t["first_try_count"] == 2
        assert prog["total_sessions"] == 2
        assert prog["solved_sessions"] == 2
        assert prog["first_try_accuracy"] == 100


def test_demo_learner_records_never_leak_into_student_default(tmp_path: Path):
    _setup_isolated_db(tmp_path)
    with TestClient(app) as client:
        start = client.post("/api/demos/start", json={"scenario": "quick_learner"}).json()
        sid = start["session_id"]
        demo_lid = start["learner_id"]
        assert demo_lid != "student-default"
        ext = start["extraction"]

        # Even if a client mistakenly sends learner_id='student-default' for a demo session,
        # the backend must preserve the demo session's original learner_id.
        v = client.post(
            f"/api/sessions/{sid}/verify",
            json={
                "learner_id": "student-default",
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
        assert v.status_code == 200
        assert v.json()["learner_id"] == demo_lid

        # Student Workspace ('student-default') must remain completely untouched
        student_prog = client.get("/api/learners/student-default/progress").json()
        assert student_prog["total_sessions"] == 0
        assert student_prog["overall_mastery"] is None
        assert student_prog["misconceptions"] == []

        # Demo learner owns its own recorded attempt and misconception
        demo_prog = client.get(f"/api/learners/{demo_lid}/progress").json()
        assert demo_prog["total_sessions"] == 1
        assert demo_prog["overall_mastery"] is not None


def test_successful_repair_updates_session_completion_counts(tmp_path: Path):
    _setup_isolated_db(tmp_path)
    with TestClient(app) as client:
        client.post(
            "/api/sessions/sess-comp-1/verify",
            json={
                "learner_id": "student-default",
                "question_text": "Solve 3(x - 4) = 15",
                "question_expression": "3*(x - 4) = 15",
                "topic": "Distributive property",
                "target_variable": "x",
                "steps": [
                    {"step_number": 1, "expression": "3*x - 4 = 15", "confirmed": True},
                ],
            },
        )
        before = client.get("/api/learners/student-default/progress").json()
        assert before["total_sessions"] == 1
        assert before["solved_sessions"] == 0
        assert _topic_entry(before, "Distributive property")["solved_count"] == 0

        rep = client.post(
            "/api/investigations/sess-comp-1/repair",
            json={
                "learner_id": "student-default",
                "rewritten_steps": [
                    "3*x - 12 = 15",
                    "3*x = 27",
                    "x = 9",
                ],
            },
        )
        assert rep.status_code == 200
        assert rep.json()["is_valid"] is True
        assert rep.json()["is_complete_solution"] is True

        after = client.get("/api/learners/student-default/progress").json()
        assert after["total_sessions"] == 1
        assert after["solved_sessions"] == 1
        assert _topic_entry(after, "Distributive property")["solved_count"] == 1
        assert after["recent_sessions"][0]["all_steps_valid"] is True
        assert after["recent_sessions"][0]["is_complete_solution"] is True


def test_dashboard_counts_remain_accurate_beyond_ten_sessions(tmp_path: Path):
    _setup_isolated_db(tmp_path)
    with TestClient(app) as client:
        # Run 12 distinct sessions: 10 solved cleanly, 2 failed
        for i in range(12):
            is_solved = i < 10
            steps = (
                [{"step_number": 1, "expression": "x = 5", "confirmed": True}]
                if is_solved
                else [{"step_number": 1, "expression": "x = 99", "confirmed": True}]
            )
            r = client.post(
                f"/api/sessions/sess-bulk-{i:02d}/verify",
                json={
                    "learner_id": "student-default",
                    "question_text": f"Solve x + {i} = {i + 5}",
                    "question_expression": f"x + {i} = {i + 5}",
                    "topic": "One-step equations",
                    "target_variable": "x",
                    "steps": steps,
                },
            )
            assert r.status_code == 200

        prog = client.get("/api/learners/student-default/progress").json()
        assert len(prog["recent_sessions"]) == 10  # UI list stays capped at 10
        assert prog["total_sessions"] == 12        # True SQL aggregate count
        assert prog["solved_sessions"] == 10       # True SQL aggregate solved count
        t = _topic_entry(prog, "One-step equations")
        assert t["attempts"] == 12
        assert t["solved_count"] == 10
        assert t["first_try_count"] == 10


def test_first_try_accuracy_remains_distinct_from_eventual_mastery(tmp_path: Path):
    _setup_isolated_db(tmp_path)
    with TestClient(app) as client:
        # Session 1: fails initially, then repaired completely -> solved=1, first_try=0
        client.post(
            "/api/sessions/sess-fta-1/verify",
            json={
                "learner_id": "student-default",
                "question_text": "Solve (x - 2)(x - 3) = 6",
                "question_expression": "(x - 2)*(x - 3) = 6",
                "topic": "Factored quadratic equations",
                "target_variable": "x",
                "steps": [
                    {"step_number": 1, "expression": "x - 2 = 6 or x - 3 = 6", "confirmed": True},
                ],
            },
        )
        client.post(
            "/api/investigations/sess-fta-1/repair",
            json={
                "learner_id": "student-default",
                "rewritten_steps": [
                    "x^2 - 5*x + 6 = 6",
                    "x^2 - 5*x = 0",
                    "x = 0 or x = 5",
                ],
            },
        )

        # Session 2: solved cleanly on first try without hints -> solved=2, first_try=1
        client.post(
            "/api/sessions/sess-fta-2/verify",
            json={
                "learner_id": "student-default",
                "question_text": "Solve (x - 1)(x - 4) = 0",
                "question_expression": "(x - 1)*(x - 4) = 0",
                "topic": "Factored quadratic equations",
                "target_variable": "x",
                "steps": [
                    {"step_number": 1, "expression": "x - 1 = 0 or x - 4 = 0", "confirmed": True},
                    {"step_number": 2, "expression": "x = 1 or x = 4", "confirmed": True},
                ],
            },
        )

        prog = client.get("/api/learners/student-default/progress").json()
        t = _topic_entry(prog, "Factored quadratic equations")
        assert t["attempts"] == 2
        assert t["solved_count"] == 2
        assert t["first_try_count"] == 1
        # Eventual mastery (repaired + first-try solved) is high, while first-try accuracy is strictly 50% (1/2)
        assert prog["first_try_accuracy"] == 50
        assert prog["overall_mastery"] is not None
        assert prog["overall_mastery"] > prog["first_try_accuracy"]


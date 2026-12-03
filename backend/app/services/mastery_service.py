from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from ..database import get_connection
from ..models import (
    ErrorCategory,
    LearnerPersona,
    LearnerProgressResponse,
    MisconceptionCount,
    SessionHistoryItem,
    TopicMasteryItem,
    TopicName,
)

ALL_TOPICS: list[TopicName] = [
    "One-step equations",
    "Two-step equations",
    "Variables on both sides",
    "Distributive property",
    "Factored quadratic equations",
]

MISCONCEPTION_LABELS: dict[str, str] = {
    "zero_product_misconception": "Zero-Product Property (Non-Zero RHS)",
    "sign_error": "Sign Flip / Negative Handling",
    "distribution_error": "Distributive Property Expansion",
    "transposition_error": "Transposing Across '='",
    "factoring_error": "Factoring / Grouping",
    "arithmetic_error": "Arithmetic Calculation",
    "quadratic_formula_error": "Formula Substitution",
    "algebraic_mismatch": "Algebraic Transformation",
    "incomplete_solution": "Unfinished Final Isolation",
    "parse_error": "Notation / Expression Formatting",
}


def _status_for_score(score: Optional[int], attempts: int) -> str:
    if attempts == 0 or score is None:
        return "Not assessed"
    if score >= 85:
        return "Mastered"
    if score >= 68:
        return "Proficient"
    if score >= 45:
        return "Building"
    return "Needs Practice"


def classify_learner_persona(
    learner_id: str,
    total_sessions: int,
    first_try_accuracy: Optional[int],
    avg_hints: Optional[float],
    overall_mastery: Optional[int],
    misconception_total: int,
) -> LearnerPersona:
    if total_sessions == 0:
        if learner_id == "demo-quick-learner":
            return "Quick Learner"
        if learner_id == "demo-confused-learner":
            return "Needs Scaffolding"
        return "Not assessed"

    hints_val = avg_hints if avg_hints is not None else 0.0
    mastery_val = overall_mastery if overall_mastery is not None else 0
    acc_val = first_try_accuracy if first_try_accuracy is not None else 0

    if hints_val >= 2.0 or misconception_total >= 2 or mastery_val < 52:
        return "Needs Scaffolding"
    if (hints_val <= 1.2 and mastery_val >= 72) or (acc_val >= 65 and hints_val <= 1.2):
        return "Quick Learner"
    return "Steady Builder"


def update_mastery_after_verification(
    learner_id: str,
    topic: TopicName,
    all_steps_valid: bool,
    is_complete_solution: bool,
    first_error_category: ErrorCategory,
    hints_used: int,
    is_retry: bool,
    valid_step_ratio: float = 0.5,
    session_id: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> tuple[int, int, LearnerPersona, int]:
    """
    Update persistent topic mastery & misconception counters in SQLite strictly from verified sessions.
    Enforces session-level idempotency when `session_id` is supplied:
      - At most one initial-attempt outcome (attempts += 1, initial mastery delta, optional first-try credit).
      - At most one repair/completion credit per session (solved_count += 1 on complete fix).
      - At most one misconception increment per (session_id, error_category).
    Never fabricates baseline mastery prior to a real attempt.
    Returns (mastery_delta, updated_topic_mastery, learner_persona, total_misconceptions).
    """
    now = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO learners (learner_id, display_name, created_at)
            VALUES (?, ?, ?)
            """,
            (learner_id, learner_id.replace("-", " ").title(), now),
        )
        row = conn.execute(
            """
            SELECT mastery_score, attempts, solved_count, first_try_count, total_hints_used
            FROM topic_mastery
            WHERE learner_id = ? AND topic = ?
            """,
            (learner_id, topic),
        ).fetchone()

        ledger = None
        if session_id:
            ledger = conn.execute(
                """
                SELECT initial_recorded, initial_solved, repair_credited
                FROM session_mastery_ledger
                WHERE session_id = ?
                """,
                (session_id,),
            ).fetchone()

        initial_already_recorded = bool(ledger and int(ledger["initial_recorded"]) == 1)
        initial_already_solved = bool(ledger and int(ledger["initial_solved"]) == 1)
        repair_already_credited = bool(ledger and int(ledger["repair_credited"]) == 1)

        is_first_assessment = row is None or int(row["attempts"]) == 0
        current_score = int(row["mastery_score"]) if row is not None else 0
        attempts = int(row["attempts"]) if row is not None else 0
        solved_count = int(row["solved_count"]) if row is not None else 0
        first_try_count = int(row["first_try_count"]) if row is not None else 0
        total_hints = int(row["total_hints_used"]) if row is not None else 0

        delta = 0
        new_score = current_score
        should_write_topic_mastery = False
        next_initial_solved = 1 if initial_already_solved else 0
        next_repair_credited = 1 if repair_already_credited else 0

        if not initial_already_recorded:
            # First recorded verification for this session (or legacy caller without session_id)
            should_write_topic_mastery = True
            if is_first_assessment:
                attempts = 1
                solved_count = 0
                first_try_count = 0
                total_hints = 0
                if all_steps_valid and is_complete_solution:
                    if not is_retry and hints_used == 0:
                        new_score = 86
                        first_try_count = 1
                    elif hints_used <= 1:
                        new_score = 78
                    elif hints_used == 2:
                        new_score = 64
                    else:
                        new_score = 54
                    solved_count = 1
                    next_initial_solved = 1
                elif all_steps_valid and not is_complete_solution:
                    new_score = 62
                else:
                    # Honest initial score proportional to valid transformations achieved before first error
                    new_score = max(26, min(58, round(24 + valid_step_ratio * 36)))
                delta = new_score
            else:
                attempts = attempts + (0 if (session_id is None and is_retry) else 1)
                if all_steps_valid and is_complete_solution:
                    if not is_retry and hints_used == 0:
                        delta = 14
                        first_try_count += 1
                    elif hints_used <= 1:
                        delta = 26 if current_score < 60 else 14
                    elif hints_used == 2:
                        delta = 18 if current_score < 55 else 10
                    else:
                        delta = 16 if current_score < 50 else 9
                    solved_count += 1
                    next_initial_solved = 1
                elif all_steps_valid and not is_complete_solution:
                    delta = 5
                else:
                    delta = -6 if is_retry else -5
                new_score = max(15, min(100, current_score + delta))
        else:
            # Subsequent verification or repair on the SAME session_id:
            # Never increment attempts or first_try_count; allow at most ONE repair completion credit.
            if all_steps_valid and not initial_already_solved and not repair_already_credited:
                should_write_topic_mastery = True
                if is_complete_solution:
                    if hints_used <= 1:
                        delta = 26 if current_score < 60 else 14
                    elif hints_used == 2:
                        delta = 18 if current_score < 55 else 10
                    else:
                        delta = 16 if current_score < 50 else 9
                    solved_count += 1
                else:
                    delta = 5
                new_score = max(15, min(100, current_score + delta))
                next_repair_credited = 1
            else:
                delta = 0
                new_score = current_score

        if should_write_topic_mastery:
            conn.execute(
                """
                INSERT INTO topic_mastery (
                    learner_id, topic, mastery_score, attempts, solved_count,
                    first_try_count, total_hints_used, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(learner_id, topic) DO UPDATE SET
                    mastery_score = excluded.mastery_score,
                    attempts = excluded.attempts,
                    solved_count = excluded.solved_count,
                    first_try_count = excluded.first_try_count,
                    total_hints_used = excluded.total_hints_used,
                    updated_at = excluded.updated_at
                """,
                (
                    learner_id,
                    topic,
                    new_score,
                    attempts,
                    solved_count,
                    first_try_count,
                    total_hints,
                    now,
                ),
            )

        if session_id:
            conn.execute(
                """
                INSERT INTO session_mastery_ledger (
                    session_id, learner_id, topic, initial_recorded,
                    initial_solved, repair_credited, updated_at
                ) VALUES (?, ?, ?, 1, ?, ?, ?)
                ON CONFLICT(session_id) DO UPDATE SET
                    initial_recorded = 1,
                    initial_solved = MAX(session_mastery_ledger.initial_solved, excluded.initial_solved),
                    repair_credited = MAX(session_mastery_ledger.repair_credited, excluded.repair_credited),
                    updated_at = excluded.updated_at
                """,
                (session_id, learner_id, topic, next_initial_solved, next_repair_credited, now),
            )

        # Log deterministic SymPy misconception at most once per (session_id, first_error_category)
        if not all_steps_valid and first_error_category not in ("none", "parse_error"):
            should_increment_misc = True
            if session_id:
                cur = conn.execute(
                    """
                    INSERT OR IGNORE INTO session_misconceptions (
                        session_id, learner_id, category, recorded_at
                    ) VALUES (?, ?, ?, ?)
                    """,
                    (session_id, learner_id, first_error_category, now),
                )
                should_increment_misc = cur.rowcount > 0

            if should_increment_misc:
                conn.execute(
                    """
                    INSERT INTO misconceptions (learner_id, category, count, updated_at)
                    VALUES (?, ?, 1, ?)
                    ON CONFLICT(learner_id, category) DO UPDATE SET
                        count = count + 1,
                        updated_at = excluded.updated_at
                    """,
                    (learner_id, first_error_category, now),
                )

        misc_sum_row = conn.execute(
            "SELECT COALESCE(SUM(count), 0) AS total FROM misconceptions WHERE learner_id = ?",
            (learner_id,),
        ).fetchone()
        total_misconceptions = int(misc_sum_row["total"]) if misc_sum_row else 0

    progress = get_learner_progress(learner_id, db_path=db_path)
    return delta, new_score, progress.persona, total_misconceptions


def award_bridge_mastery_bonus(
    learner_id: str,
    topic: TopicName,
    bonus: int = 4,
    db_path: Optional[Path] = None,
) -> Optional[int]:
    """Award a small mastery progression step when a student solves a SymPy-verified bridge question."""
    now = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT mastery_score, attempts FROM topic_mastery WHERE learner_id = ? AND topic = ?",
            (learner_id, topic),
        ).fetchone()
        if not row or int(row["attempts"]) == 0:
            return None
        updated = min(100, int(row["mastery_score"]) + bonus)
        conn.execute(
            "UPDATE topic_mastery SET mastery_score = ?, updated_at = ? WHERE learner_id = ? AND topic = ?",
            (updated, now, learner_id, topic),
        )
        return updated


def award_transfer_mastery_bonus_once(
    session_id: str,
    learner_id: str,
    topic: TopicName,
    bonus: int = 8,
    db_path: Optional[Path] = None,
) -> tuple[bool, Optional[int]]:
    """
    Atomically record transfer completion and award at most ONE transfer bonus per session_id,
    regardless of twin_id or repeated submissions, inside a single SQLite transaction.
    Returns (awarded, updated_mastery_score).
    """
    now = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        existing = conn.execute(
            """
            SELECT 1 FROM bridge_completions
            WHERE session_id = ? AND (question_id = 'twin_transfer' OR question_id LIKE 'twin:%')
            LIMIT 1
            """,
            (session_id,),
        ).fetchone()
        if existing:
            return False, None

        cur = conn.execute(
            """
            INSERT OR IGNORE INTO bridge_completions (session_id, question_id, learner_id, completed_at)
            VALUES (?, 'twin_transfer', ?, ?)
            """,
            (session_id, learner_id, now),
        )
        if cur.rowcount == 0:
            return False, None

        row = conn.execute(
            "SELECT mastery_score, attempts FROM topic_mastery WHERE learner_id = ? AND topic = ?",
            (learner_id, topic),
        ).fetchone()
        if not row or int(row["attempts"]) == 0:
            return True, None

        updated = min(100, int(row["mastery_score"]) + bonus)
        conn.execute(
            "UPDATE topic_mastery SET mastery_score = ?, updated_at = ? WHERE learner_id = ? AND topic = ?",
            (updated, now, learner_id, topic),
        )
        return True, updated


def get_learner_progress(
    learner_id: str,
    db_path: Optional[Path] = None,
) -> LearnerProgressResponse:
    with get_connection(db_path) as conn:
        learner_row = conn.execute(
            "SELECT display_name FROM learners WHERE learner_id = ?",
            (learner_id,),
        ).fetchone()
        display_name = learner_row["display_name"] if learner_row else "Class 10 Student"

        topic_rows = conn.execute(
            """
            SELECT topic, mastery_score, attempts, solved_count, first_try_count, total_hints_used
            FROM topic_mastery
            WHERE learner_id = ?
            """,
            (learner_id,),
        ).fetchall()
        topic_map = {r["topic"]: dict(r) for r in topic_rows}

        topics: list[TopicMasteryItem] = []
        assessed_scores: list[int] = []
        total_attempts = 0
        total_first_try = 0

        for topic in ALL_TOPICS:
            row = topic_map.get(topic)
            if row and int(row["attempts"]) > 0:
                attempts = int(row["attempts"])
                score: Optional[int] = int(row["mastery_score"])
                solved = int(row["solved_count"])
                first_try = int(row["first_try_count"])
                hints = int(row["total_hints_used"])
                avg_h: Optional[float] = round(hints / attempts, 2)
                assessed_scores.append(score)
                total_attempts += attempts
                total_first_try += first_try
            else:
                attempts = 0
                score = None
                solved = 0
                first_try = 0
                avg_h = None

            topics.append(
                TopicMasteryItem(
                    topic=topic,
                    mastery_score=score,
                    attempts=attempts,
                    solved_count=solved,
                    first_try_count=first_try,
                    average_hints_used=avg_h,
                    status=_status_for_score(score, attempts),  # type: ignore[arg-type]
                )
            )

        misc_rows = conn.execute(
            """
            SELECT category, count
            FROM misconceptions
            WHERE learner_id = ? AND count > 0
            ORDER BY count DESC, updated_at DESC
            """,
            (learner_id,),
        ).fetchall()
        misconceptions = [
            MisconceptionCount(
                category=r["category"],
                label=MISCONCEPTION_LABELS.get(r["category"], r["category"].replace("_", " ").title()),
                count=int(r["count"]),
            )
            for r in misc_rows
        ]
        misconception_total = sum(m.count for m in misconceptions)

        session_agg = conn.execute(
            """
            SELECT
                COUNT(*) AS total_sessions,
                COALESCE(SUM(CASE WHEN all_steps_valid = 1 AND is_complete_solution = 1 THEN 1 ELSE 0 END), 0) AS solved_sessions,
                AVG(COALESCE(max_hint_level, 0)) AS avg_hints
            FROM tutor_sessions
            WHERE learner_id = ? AND verification_json IS NOT NULL
            """,
            (learner_id,),
        ).fetchone()

        session_rows = conn.execute(
            """
            SELECT session_id, topic, question_text, question_expression,
                   all_steps_valid, is_complete_solution, first_incorrect_step,
                   first_error_category, max_hint_level, mastery_delta, created_at
            FROM tutor_sessions
            WHERE learner_id = ? AND verification_json IS NOT NULL
            ORDER BY updated_at DESC
            LIMIT 10
            """,
            (learner_id,),
        ).fetchall()

        recent_sessions = [
            SessionHistoryItem(
                session_id=r["session_id"],
                topic=r["topic"] if r["topic"] in ALL_TOPICS else "Two-step equations",
                question_text=r["question_text"],
                question_expression=r["question_expression"],
                all_steps_valid=bool(r["all_steps_valid"]),
                is_complete_solution=bool(r["is_complete_solution"]),
                first_incorrect_step=r["first_incorrect_step"],
                first_error_category=r["first_error_category"],
                max_hint_level=int(r["max_hint_level"] or 0),
                mastery_delta=int(r["mastery_delta"] or 0),
                created_at=r["created_at"],
            )
            for r in session_rows
        ]

    total_sessions = int(session_agg["total_sessions"]) if session_agg else 0
    solved_sessions = int(session_agg["solved_sessions"]) if session_agg else 0
    overall_mastery: Optional[int] = (
        round(sum(assessed_scores) / len(assessed_scores)) if assessed_scores else None
    )
    first_try_accuracy: Optional[int] = (
        round((total_first_try / total_attempts) * 100) if total_attempts > 0 else None
    )
    avg_hints_per_problem: Optional[float] = (
        round(float(session_agg["avg_hints"]), 2)
        if session_agg and total_sessions > 0 and session_agg["avg_hints"] is not None
        else None
    )

    persona = classify_learner_persona(
        learner_id=learner_id,
        total_sessions=total_sessions,
        first_try_accuracy=first_try_accuracy,
        avg_hints=avg_hints_per_problem,
        overall_mastery=overall_mastery,
        misconception_total=misconception_total,
    )

    if total_sessions == 0:
        recommendation = "No verified attempts yet. Upload a question photo and handwritten working (or try a learner demo) to assess linear-equation mastery."
    elif misconceptions:
        top_misc = misconceptions[0].label
        if persona == "Quick Learner":
            recommendation = f"Strong reasoning pace! Keep a quick eye on {top_misc.lower()} and move on to Distributive property equations."
        elif persona == "Needs Scaffolding":
            recommendation = f"Reinforce {top_misc.lower()} with the concept card and short bridge warm-ups before multi-step problems."
        else:
            recommendation = f"Steady progress. Practising one more equation focusing on {top_misc.lower()} will lock in accuracy."
    else:
        recommendation = "Clean algebraic steps so far! Try a Distributive property or Variables on both sides equation next."

    return LearnerProgressResponse(
        learner_id=learner_id,
        display_name=display_name,
        persona=persona,
        overall_mastery=overall_mastery,
        total_sessions=total_sessions,
        solved_sessions=solved_sessions,
        first_try_accuracy=first_try_accuracy,
        average_hints_per_problem=avg_hints_per_problem,
        recommendation=recommendation,
        topics=topics,
        misconceptions=misconceptions,
        recent_sessions=recent_sessions,
    )

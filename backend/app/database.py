from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

from .config import settings


def _get_db_path() -> Path:
    path = Path(settings.stepwise_db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


@contextmanager
def get_connection(db_path: Optional[Path] = None) -> Iterator[sqlite3.Connection]:
    path = db_path or _get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db(db_path: Optional[Path] = None) -> None:
    with get_connection(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS learners (
                learner_id TEXT PRIMARY KEY,
                display_name TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS topic_mastery (
                learner_id TEXT NOT NULL,
                topic TEXT NOT NULL,
                mastery_score INTEGER NOT NULL DEFAULT 0,
                attempts INTEGER NOT NULL DEFAULT 0,
                solved_count INTEGER NOT NULL DEFAULT 0,
                first_try_count INTEGER NOT NULL DEFAULT 0,
                total_hints_used INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (learner_id, topic)
            );

            CREATE TABLE IF NOT EXISTS misconceptions (
                learner_id TEXT NOT NULL,
                category TEXT NOT NULL,
                count INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (learner_id, category)
            );

            CREATE TABLE IF NOT EXISTS bridge_completions (
                session_id TEXT NOT NULL,
                question_id TEXT NOT NULL,
                learner_id TEXT NOT NULL,
                completed_at TEXT NOT NULL,
                PRIMARY KEY (session_id, question_id)
            );

            CREATE TABLE IF NOT EXISTS session_mastery_ledger (
                session_id TEXT PRIMARY KEY,
                learner_id TEXT NOT NULL,
                topic TEXT NOT NULL,
                initial_recorded INTEGER NOT NULL DEFAULT 0,
                initial_solved INTEGER NOT NULL DEFAULT 0,
                repair_credited INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS session_misconceptions (
                session_id TEXT NOT NULL,
                learner_id TEXT NOT NULL,
                category TEXT NOT NULL,
                recorded_at TEXT NOT NULL,
                PRIMARY KEY (session_id, category)
            );

            CREATE TABLE IF NOT EXISTS investigations (
                session_id TEXT PRIMARY KEY,
                learner_id TEXT NOT NULL,
                status TEXT NOT NULL,
                state_json TEXT NOT NULL,
                probe_response_json TEXT,
                repair_verified INTEGER NOT NULL DEFAULT 0,
                transfer_verified INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS tutor_sessions (
                session_id TEXT PRIMARY KEY,
                learner_id TEXT NOT NULL,
                topic TEXT NOT NULL,
                question_text TEXT NOT NULL,
                question_expression TEXT NOT NULL,
                target_variable TEXT NOT NULL DEFAULT 'x',
                extraction_json TEXT,
                images_json TEXT,
                verification_json TEXT,
                all_steps_valid INTEGER NOT NULL DEFAULT 0,
                is_complete_solution INTEGER NOT NULL DEFAULT 0,
                first_incorrect_step INTEGER,
                first_error_category TEXT NOT NULL DEFAULT 'none',
                max_hint_level INTEGER NOT NULL DEFAULT 0,
                mastery_delta INTEGER NOT NULL DEFAULT 0,
                is_demo INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        # Non-destructive additive migration for existing SQLite databases
        cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(tutor_sessions)").fetchall()
        }
        if "images_json" not in cols:
            conn.execute("ALTER TABLE tutor_sessions ADD COLUMN images_json TEXT")

        now = datetime.now(timezone.utc).isoformat()
        defaults = [
            ("student-default", "Student Workspace"),
            ("demo-quick-learner", "Sample Exercise · Linear Sign Check"),
            ("demo-confused-learner", "Sample Exercise · Distributive Property"),
        ]
        for learner_id, display_name in defaults:
            conn.execute(
                """
                INSERT INTO learners (learner_id, display_name, created_at)
                VALUES (?, ?, ?)
                ON CONFLICT(learner_id) DO UPDATE SET display_name = excluded.display_name
                """,
                (learner_id, display_name, now),
            )


def save_session_extraction(
    session_id: str,
    learner_id: str,
    extraction: dict[str, Any],
    is_demo: bool = False,
    images: Optional[list[dict[str, Any]]] = None,
    db_path: Optional[Path] = None,
) -> None:
    now = datetime.now(timezone.utc).isoformat()
    images_payload = json.dumps(images) if images is not None else None
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO learners (learner_id, display_name, created_at)
            VALUES (?, ?, ?)
            """,
            (learner_id, learner_id.replace("-", " ").title(), now),
        )
        conn.execute(
            """
            INSERT INTO tutor_sessions (
                session_id, learner_id, topic, question_text, question_expression,
                target_variable, extraction_json, images_json, is_demo, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET
                topic = excluded.topic,
                question_text = excluded.question_text,
                question_expression = excluded.question_expression,
                target_variable = excluded.target_variable,
                extraction_json = excluded.extraction_json,
                images_json = COALESCE(excluded.images_json, tutor_sessions.images_json),
                updated_at = excluded.updated_at
            """,
            (
                session_id,
                learner_id,
                extraction.get("topic", "Two-step equations"),
                extraction.get("question_text", ""),
                extraction.get("question_expression", ""),
                extraction.get("target_variable", "x"),
                json.dumps(extraction),
                images_payload,
                1 if is_demo else 0,
                now,
                now,
            ),
        )


def get_session(session_id: str, db_path: Optional[Path] = None) -> Optional[dict[str, Any]]:
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM tutor_sessions WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        if not row:
            return None
        data = dict(row)
        data["extraction"] = json.loads(data["extraction_json"]) if data["extraction_json"] else None
        data["images"] = json.loads(data["images_json"]) if data.get("images_json") else []
        data["verification"] = json.loads(data["verification_json"]) if data["verification_json"] else None
        return data


def update_session_verification(
    session_id: str,
    learner_id: str,
    topic: str,
    question_text: str,
    question_expression: str,
    target_variable: str,
    verification: dict[str, Any],
    mastery_delta: int,
    db_path: Optional[Path] = None,
) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        existing = conn.execute(
            "SELECT session_id FROM tutor_sessions WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        if existing:
            conn.execute(
                """
                UPDATE tutor_sessions
                SET learner_id = ?,
                    topic = ?,
                    question_text = ?,
                    question_expression = ?,
                    target_variable = ?,
                    verification_json = ?,
                    all_steps_valid = ?,
                    is_complete_solution = ?,
                    first_incorrect_step = ?,
                    first_error_category = ?,
                    mastery_delta = ?,
                    updated_at = ?
                WHERE session_id = ?
                """,
                (
                    learner_id,
                    topic,
                    question_text,
                    question_expression,
                    target_variable,
                    json.dumps(verification),
                    1 if verification.get("all_steps_valid") else 0,
                    1 if verification.get("is_complete_solution") else 0,
                    verification.get("first_incorrect_step"),
                    verification.get("first_error_category", "none"),
                    mastery_delta,
                    now,
                    session_id,
                ),
            )
        else:
            conn.execute(
                """
                INSERT INTO tutor_sessions (
                    session_id, learner_id, topic, question_text, question_expression,
                    target_variable, verification_json, all_steps_valid,
                    is_complete_solution, first_incorrect_step, first_error_category,
                    mastery_delta, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    learner_id,
                    topic,
                    question_text,
                    question_expression,
                    target_variable,
                    json.dumps(verification),
                    1 if verification.get("all_steps_valid") else 0,
                    1 if verification.get("is_complete_solution") else 0,
                    verification.get("first_incorrect_step"),
                    verification.get("first_error_category", "none"),
                    mastery_delta,
                    now,
                    now,
                ),
            )


def save_investigation_state(
    session_id: str,
    learner_id: str,
    state: dict[str, Any],
    probe_response: Optional[dict[str, Any]] = None,
    db_path: Optional[Path] = None,
) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO investigations (
                session_id, learner_id, status, state_json, probe_response_json,
                repair_verified, transfer_verified, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET
                status = excluded.status,
                state_json = excluded.state_json,
                probe_response_json = COALESCE(excluded.probe_response_json, investigations.probe_response_json),
                repair_verified = excluded.repair_verified,
                transfer_verified = excluded.transfer_verified,
                updated_at = excluded.updated_at
            """,
            (
                session_id,
                learner_id,
                state.get("status", "awaiting_probe"),
                json.dumps(state),
                json.dumps(probe_response) if probe_response is not None else None,
                1 if state.get("repair_verified") else 0,
                1 if state.get("transfer_verified") else 0,
                now,
            ),
        )


def get_investigation_state(
    session_id: str,
    db_path: Optional[Path] = None,
) -> Optional[dict[str, Any]]:
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM investigations WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        if not row:
            return None
        return json.loads(row["state_json"])


def record_hint_usage(
    session_id: str,
    level: int,
    db_path: Optional[Path] = None,
) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT max_hint_level, learner_id, topic FROM tutor_sessions WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        if not row:
            return
        prev_max = int(row["max_hint_level"] or 0)
        new_max = max(prev_max, level)
        added = max(0, new_max - prev_max)
        conn.execute(
            "UPDATE tutor_sessions SET max_hint_level = ?, updated_at = ? WHERE session_id = ?",
            (new_max, now, session_id),
        )
        if added > 0:
            conn.execute(
                """
                UPDATE topic_mastery
                SET total_hints_used = total_hints_used + ?, updated_at = ?
                WHERE learner_id = ? AND topic = ?
                """,
                (added, now, row["learner_id"], row["topic"]),
            )


def mark_session_repaired_in_history(
    session_id: str,
    is_complete_solution: bool,
    mastery_delta: int = 0,
    db_path: Optional[Path] = None,
) -> None:
    """Update tutor_sessions completion columns when /repair verifies a valid fix."""
    now = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        conn.execute(
            """
            UPDATE tutor_sessions
            SET all_steps_valid = 1,
                is_complete_solution = CASE WHEN ? = 1 THEN 1 ELSE is_complete_solution END,
                mastery_delta = CASE WHEN ? != 0 THEN ? ELSE mastery_delta END,
                updated_at = ?
            WHERE session_id = ?
            """,
            (1 if is_complete_solution else 0, mastery_delta, mastery_delta, now, session_id),
        )


def record_bridge_completion(
    session_id: str,
    question_id: str,
    learner_id: str,
    db_path: Optional[Path] = None,
) -> bool:
    now = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        existing = conn.execute(
            "SELECT 1 FROM bridge_completions WHERE session_id = ? AND question_id = ?",
            (session_id, question_id),
        ).fetchone()
        if existing:
            return False
        conn.execute(
            """
            INSERT INTO bridge_completions (session_id, question_id, learner_id, completed_at)
            VALUES (?, ?, ?, ?)
            """,
            (session_id, question_id, learner_id, now),
        )
        return True

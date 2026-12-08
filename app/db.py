"""SQLite persistence for Parchahi.

This module is deliberately dependency-free: sqlite3 is part of Python.
Only ``create_case`` and ``transition`` are allowed to write a case state or
an event.  Every transition writes exactly one event row.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import config

# Kept as a module-level Path so tests can monkeypatch it to a temp location.
DB_PATH: Path = config.DB_PATH

_ALLOWED_TRANSITIONS: frozenset[tuple[str, str]] = frozenset(
    {
        ("found", "confirmed"),
        ("found", "dismissed"),
        ("confirmed", "noticed"),
        ("noticed", "resolved"),
        ("noticed", "escalated"),
    }
)

_BOOL_FIELDS = ("label_present", "intimate")


def _now() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="microseconds")
        .replace("+00:00", "Z")
    )


def _as_due_at(value: Any) -> Any:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    return value


def _payload_json(payload: Any) -> str:
    if payload is None:
        return "{}"
    return json.dumps(payload, ensure_ascii=False, default=str)


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(DB_PATH), timeout=30.0)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 30000")
    return connection


def _with_bools(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    for field in _BOOL_FIELDS:
        if field in data and data[field] is not None:
            data[field] = bool(data[field])
    return data


def init_db() -> None:
    """Create the database folder and all tables. Safe to call repeatedly."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = _connect()
    try:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                name        TEXT NOT NULL,
                embedding   BLOB NOT NULL,
                created_at  TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS cases (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id         INTEGER NOT NULL,
                platform        TEXT NOT NULL,
                post_url        TEXT NOT NULL,
                face_score      REAL,
                pdq_hash        BLOB,
                cluster_id      TEXT,
                cluster_size    INTEGER NOT NULL DEFAULT 1,
                fake_score      REAL,
                nsfw_score      REAL,
                label_present   INTEGER NOT NULL DEFAULT 0,
                intimate        INTEGER NOT NULL DEFAULT 0,
                state           TEXT NOT NULL,
                due_at          TEXT,
                created_at      TEXT NOT NULL,
                updated_at      TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS events (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                case_id         INTEGER NOT NULL,
                kind            TEXT NOT NULL,
                payload_json    TEXT NOT NULL DEFAULT '{}',
                created_at      TEXT NOT NULL,
                FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_cases_user_id ON cases(user_id);
            CREATE INDEX IF NOT EXISTS idx_events_case_id ON events(case_id);

            -- Audit only. Deliberately no image, no embedding, no URLs, and no
            -- link to the cases/events tables: an online check never becomes a
            -- case by itself.
            CREATE TABLE IF NOT EXISTS online_checks (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                subject_label   TEXT NOT NULL,
                consent_at      TEXT NOT NULL,
                result_count    INTEGER NOT NULL DEFAULT 0,
                provider        TEXT NOT NULL
            );
            """
        )
        connection.commit()
    finally:
        connection.close()


def create_user(name: str, embedding_bytes: bytes) -> int:
    connection = _connect()
    try:
        cursor = connection.execute(
            "INSERT INTO users (name, embedding, created_at) VALUES (?, ?, ?)",
            (name, embedding_bytes, _now()),
        )
        connection.commit()
        return int(cursor.lastrowid)
    finally:
        connection.close()


def get_user(user_id: int) -> dict[str, Any] | None:
    connection = _connect()
    try:
        row = connection.execute(
            "SELECT id, name, embedding, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        return dict(row) if row is not None else None
    finally:
        connection.close()


def delete_user(user_id: int) -> None:
    """Remove a user, their cases, and those cases' events."""
    connection = _connect()
    try:
        # Explicit deletes keep this correct even if a caller opens a
        # connection elsewhere without enabling foreign-key enforcement.
        connection.execute(
            "DELETE FROM events WHERE case_id IN "
            "(SELECT id FROM cases WHERE user_id = ?)",
            (user_id,),
        )
        connection.execute("DELETE FROM cases WHERE user_id = ?", (user_id,))
        connection.execute("DELETE FROM users WHERE id = ?", (user_id,))
        connection.commit()
    finally:
        connection.close()


def create_case(
    user_id: int,
    platform: str,
    post_url: str,
    face_score: float | None,
    pdq_hash: Any,
    cluster_id: str | None,
    cluster_size: int,
    fake_score: float | None,
    nsfw_score: float | None,
    label_present: bool,
    intimate: bool,
) -> int:
    """Create a case in ``found`` and write exactly one ``found`` event."""
    now = _now()
    connection = _connect()
    try:
        connection.execute("BEGIN IMMEDIATE")
        user = connection.execute(
            "SELECT id FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        if user is None:
            raise ValueError(f"User {user_id} does not exist")

        cursor = connection.execute(
            """
            INSERT INTO cases (
                user_id, platform, post_url, face_score, pdq_hash,
                cluster_id, cluster_size, fake_score, nsfw_score,
                label_present, intimate, state, due_at, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'found', NULL, ?, ?)
            """,
            (
                user_id,
                platform,
                post_url,
                face_score,
                pdq_hash,
                cluster_id,
                cluster_size,
                fake_score,
                nsfw_score,
                int(bool(label_present)),
                int(bool(intimate)),
                now,
                now,
            ),
        )
        case_id = int(cursor.lastrowid)
        connection.execute(
            "INSERT INTO events (case_id, kind, payload_json, created_at) "
            "VALUES (?, 'found', '{}', ?)",
            (case_id, now),
        )
        connection.commit()
        return case_id
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def transition(
    case_id: int,
    new_state: str,
    payload: Any = None,
    due_at: Any = None,
) -> None:
    """Validate and apply one state transition, writing exactly one event."""
    connection = _connect()
    try:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT state FROM cases WHERE id = ?", (case_id,)
        ).fetchone()
        if row is None:
            raise ValueError(f"Case {case_id} does not exist")

        old_state = row["state"]
        if (old_state, new_state) not in _ALLOWED_TRANSITIONS:
            raise ValueError(
                f"Illegal transition for case {case_id}: "
                f"{old_state} -> {new_state}"
            )

        now = _now()
        if due_at is None:
            connection.execute(
                "UPDATE cases SET state = ?, updated_at = ? WHERE id = ?",
                (new_state, now, case_id),
            )
        else:
            connection.execute(
                "UPDATE cases SET state = ?, due_at = ?, updated_at = ? "
                "WHERE id = ?",
                (new_state, _as_due_at(due_at), now, case_id),
            )

        connection.execute(
            "INSERT INTO events (case_id, kind, payload_json, created_at) "
            "VALUES (?, ?, ?, ?)",
            (case_id, new_state, _payload_json(payload), now),
        )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def get_case(case_id: int) -> dict[str, Any] | None:
    connection = _connect()
    try:
        row = connection.execute(
            "SELECT * FROM cases WHERE id = ?", (case_id,)
        ).fetchone()
        return _with_bools(row) if row is not None else None
    finally:
        connection.close()


def list_cases(user_id: int) -> list[dict[str, Any]]:
    connection = _connect()
    try:
        rows = connection.execute(
            "SELECT * FROM cases WHERE user_id = ? ORDER BY id ASC",
            (user_id,),
        ).fetchall()
        return [_with_bools(row) for row in rows]
    finally:
        connection.close()


def list_events(case_id: int) -> list[dict[str, Any]]:
    connection = _connect()
    try:
        rows = connection.execute(
            "SELECT * FROM events WHERE case_id = ? ORDER BY id ASC",
            (case_id,),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        connection.close()


def record_online_check(
    subject_label: str,
    consent_at: Any,
    result_count: int,
    provider: str,
) -> int:
    """Write the minimal audit row for a completed online check.

    No image, embedding, or result URL is accepted here by design. This never
    touches the cases or events tables.
    """
    connection = _connect()
    try:
        cursor = connection.execute(
            "INSERT INTO online_checks "
            "(subject_label, consent_at, result_count, provider) "
            "VALUES (?, ?, ?, ?)",
            (
                str(subject_label),
                _as_due_at(consent_at),
                int(result_count),
                str(provider),
            ),
        )
        connection.commit()
        return int(cursor.lastrowid)
    finally:
        connection.close()


def list_online_checks() -> list[dict[str, Any]]:
    """Audit rows only. Used by tests and a human reviewing what was checked."""
    connection = _connect()
    try:
        rows = connection.execute(
            "SELECT * FROM online_checks ORDER BY id ASC"
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        connection.close()

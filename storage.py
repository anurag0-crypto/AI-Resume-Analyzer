"""
storage.py
----------
Persistent storage for saved analyses, keyed by the logged-in email.

Uses SQLite, which is part of Python's standard library, rather than a
hosted database. That means no new account, no new API key, and no new
dependency to set up, matching every other choice in this project that
favored working out of the box over needing more infrastructure.

The real tradeoff, stated plainly: on a free host like Streamlit Community
Cloud, the filesystem is not guaranteed to survive a redeploy or a long
sleep and wake cycle. This gives you history that follows you across
visits while the app keeps running, not permanent cloud storage. See
ARCHITECTURE.md for the full reasoning, including why SQLite was chosen
over asking you to set up a separate hosted database for a capstone project
that already has enough moving pieces.
"""

import os
import json
import sqlite3
from datetime import datetime, timezone

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app_data.db")


def _connect():
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS analysis_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL,
            created_at TEXT NOT NULL,
            resume_filename TEXT,
            target_role TEXT,
            overall_score INTEGER,
            is_scanned INTEGER,
            structured_resume_json TEXT,
            analyst_output_json TEXT,
            critique_output_json TEXT,
            final_report_json TEXT
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_history_email ON analysis_history(email)")
    return conn


def save_analysis(email, resume_filename, target_role, is_scanned,
                   structured_resume, analyst_output, critique_output, final_report) -> int:
    """Saves one completed analysis for this email. Returns the new row id."""
    from auth import normalize_email

    conn = _connect()
    with conn:
        cur = conn.execute(
            """
            INSERT INTO analysis_history
                (email, created_at, resume_filename, target_role, overall_score, is_scanned,
                 structured_resume_json, analyst_output_json, critique_output_json, final_report_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                normalize_email(email),
                datetime.now(timezone.utc).isoformat(timespec="minutes"),
                resume_filename,
                target_role,
                final_report.get("overall_score"),
                int(bool(is_scanned)),
                json.dumps(structured_resume),
                json.dumps(analyst_output),
                json.dumps(critique_output),
                json.dumps(final_report),
            ),
        )
        new_id = cur.lastrowid
    conn.close()
    return new_id


def get_history(email, limit: int = 25) -> list:
    """Returns lightweight summary rows for this email, most recent first."""
    from auth import normalize_email

    conn = _connect()
    rows = conn.execute(
        """
        SELECT id, created_at, resume_filename, target_role, overall_score
        FROM analysis_history
        WHERE email = ?
        ORDER BY id DESC
        LIMIT ?
        """,
        (normalize_email(email), limit),
    ).fetchall()
    conn.close()
    return [
        {"id": r[0], "created_at": r[1], "resume_filename": r[2], "target_role": r[3], "overall_score": r[4]}
        for r in rows
    ]


def load_analysis(record_id: int, email: str):
    """
    Loads one full saved analysis. Requires the matching email, not just the
    id, so one saved record cannot be pulled up by id alone.
    """
    from auth import normalize_email

    conn = _connect()
    row = conn.execute(
        """
        SELECT resume_filename, target_role, is_scanned,
               structured_resume_json, analyst_output_json, critique_output_json, final_report_json
        FROM analysis_history
        WHERE id = ? AND email = ?
        """,
        (record_id, normalize_email(email)),
    ).fetchone()
    conn.close()
    if not row:
        return None
    return {
        "resume_filename": row[0],
        "target_role": row[1],
        "is_scanned": bool(row[2]),
        "structured_resume": json.loads(row[3]),
        "analyst_output": json.loads(row[4]),
        "critique_output": json.loads(row[5]),
        "final_report": json.loads(row[6]),
    }


def delete_history(email: str) -> int:
    """Deletes every saved record for this email. Returns how many rows were removed."""
    from auth import normalize_email

    conn = _connect()
    with conn:
        cur = conn.execute("DELETE FROM analysis_history WHERE email = ?", (normalize_email(email),))
        deleted = cur.rowcount
    conn.close()
    return deleted

"""
database.py — SQLite connection wrappers, CRUD helpers, and analytics queries.

Path resolution is relative to THIS file so the module works regardless of the
working directory the user launches Streamlit from.
"""

import json
import logging
import sqlite3
from contextlib import contextmanager
from pathlib import Path

logger = logging.getLogger(__name__)

# Paths resolved relative to this file → always correct, no matter the CWD
_SRC_DIR    = Path(__file__).resolve().parent
_ROOT_DIR   = _SRC_DIR.parent
DB_PATH     = _ROOT_DIR / "data" / "guardrail.db"
SCHEMA_PATH = _ROOT_DIR / "data" / "schema.sql"


@contextmanager
def get_db_connection():
    """
    Context-manager that yields a thread-safe SQLite connection and guarantees
    the connection is closed even if an exception is raised inside the block.
    """
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")   # Allows concurrent reads during writes
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Initialise the database and run any pending migrations."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    try:
        conn.executescript(SCHEMA_PATH.read_text())

        # Migration: add session_id if the db pre-dates this column
        existing = {row[1] for row in conn.execute("PRAGMA table_info(moderation_logs)")}
        if "session_id" not in existing:
            conn.execute("ALTER TABLE moderation_logs ADD COLUMN session_id TEXT")
            conn.commit()
            logger.info("Migration applied: added session_id column.")
    finally:
        conn.close()
    logger.info("Database initialised at %s", DB_PATH)


def log_interaction(
    *,
    session_id: str,
    user_text: str,
    context_window: list,
    toxicity_score: float,
    xai_reason: str,
    ai_action: str,
    moderator_status: str,
) -> int:
    """
    Insert one moderation record.  All arguments are keyword-only to prevent
    accidental positional mismatches.  Returns the new row id.
    """
    query = """
        INSERT INTO moderation_logs
            (session_id, user_text, context_window, toxicity_score,
             xai_reason, ai_action, moderator_status)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """
    params = (
        session_id,
        user_text,
        json.dumps(context_window),   # Store as proper JSON, not repr()
        toxicity_score,
        xai_reason,
        ai_action,
        moderator_status,
    )
    with get_db_connection() as conn:
        cursor = conn.execute(query, params)
        return cursor.lastrowid


def get_moderator_queue() -> list[dict]:
    """Return all records that need human review, newest first."""
    query = """
        SELECT id, timestamp, session_id, user_text, context_window,
               toxicity_score, xai_reason, moderator_status
        FROM   moderation_logs
        WHERE  moderator_status IN ('Pending', 'Overridden_by_User')
        ORDER  BY timestamp DESC
    """
    with get_db_connection() as conn:
        rows = conn.execute(query).fetchall()
    return [dict(r) for r in rows]


def update_moderator_status(log_id: int, new_status: str) -> None:
    """Update a single record's moderator classification."""
    valid = {"Confirmed_Hate", "False_Positive", "Pending", "Overridden_by_User"}
    if new_status not in valid:
        raise ValueError(f"Invalid moderator status '{new_status}'. Must be one of {valid}.")
    with get_db_connection() as conn:
        conn.execute(
            "UPDATE moderation_logs SET moderator_status = ? WHERE id = ?",
            (new_status, log_id),
        )


def get_analytics() -> dict:
    """
    Return aggregate stats used by the Analytics dashboard tab.
    All queries run in a single connection to minimise overhead.
    """
    with get_db_connection() as conn:

        def scalar(sql, params=()):
            return conn.execute(sql, params).fetchone()[0] or 0

        total      = scalar("SELECT COUNT(*) FROM moderation_logs")
        flagged    = scalar("SELECT COUNT(*) FROM moderation_logs WHERE ai_action != 'Allowed'")
        allowed    = scalar("SELECT COUNT(*) FROM moderation_logs WHERE ai_action  = 'Allowed'")
        overridden = scalar("SELECT COUNT(*) FROM moderation_logs WHERE moderator_status = 'Overridden_by_User'")
        confirmed  = scalar("SELECT COUNT(*) FROM moderation_logs WHERE moderator_status = 'Confirmed_Hate'")
        false_pos  = scalar("SELECT COUNT(*) FROM moderation_logs WHERE moderator_status = 'False_Positive'")
        avg_score  = scalar("SELECT AVG(toxicity_score) FROM moderation_logs") or 0.0

        # Last 7 days volume grouped by date
        trend_rows = conn.execute("""
            SELECT DATE(timestamp) AS day, COUNT(*) AS n
            FROM   moderation_logs
            WHERE  timestamp >= DATE('now', '-7 days')
            GROUP  BY day
            ORDER  BY day
        """).fetchall()

    return {
        "total": total,
        "flagged": flagged,
        "allowed": allowed,
        "overridden": overridden,
        "confirmed": confirmed,
        "false_positives": false_pos,
        "avg_score": avg_score,
        "trend": [dict(r) for r in trend_rows],
    }

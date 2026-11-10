import sqlite3
import json
from pathlib import Path
from datetime import datetime, timezone

DB_PATH = Path(__file__).resolve().parent / "honeychain_memory.db"


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def initialize_memory():
    """Create conversation and audio memory tables."""
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS conversation_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_memory_session
            ON conversation_messages(session_id, id)
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS audio_predictions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                file_name TEXT,
                prediction_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_audio_session
            ON audio_predictions(session_id, id)
        """)


def save_message(session_id, role, content):
    """Save one user or assistant message."""
    if not session_id or role not in ("user", "assistant"):
        raise ValueError("Valid session_id and role are required.")

    with get_connection() as conn:
        conn.execute("""
            INSERT INTO conversation_messages
            (session_id, role, content, created_at)
            VALUES (?, ?, ?, ?)
        """, (
            session_id,
            role,
            content,
            datetime.now(timezone.utc).isoformat()
        ))


def get_recent_messages(session_id, limit=20):
    """Retrieve recent messages in chronological order."""
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT role, content
            FROM conversation_messages
            WHERE session_id = ?
            ORDER BY id DESC
            LIMIT ?
        """, (session_id, limit)).fetchall()

    return [
        {"role": row["role"], "content": row["content"]}
        for row in reversed(rows)
    ]


def save_audio_prediction(session_id, file_name, prediction):
    """Persist an audio prediction against a chatbot session."""
    if not session_id or not isinstance(prediction, dict):
        raise ValueError("Valid session_id and prediction are required.")

    prediction_json = json.dumps(prediction, ensure_ascii=False)

    with get_connection() as conn:
        conn.execute("""
            INSERT INTO audio_predictions
            (session_id, file_name, prediction_json, created_at)
            VALUES (?, ?, ?, ?)
        """, (
            session_id,
            file_name,
            prediction_json,
            datetime.now(timezone.utc).isoformat()
        ))


def get_latest_audio_prediction(session_id):
    """Retrieve the latest saved audio prediction for a session."""
    if not session_id:
        return None

    with get_connection() as conn:
        row = conn.execute("""
            SELECT file_name, prediction_json, created_at
            FROM audio_predictions
            WHERE session_id = ?
            ORDER BY id DESC
            LIMIT 1
        """, (session_id,)).fetchone()

    if not row:
        return None

    return {
        "file_name": row["file_name"],
        "prediction": json.loads(row["prediction_json"]),
        "created_at": row["created_at"],
    }
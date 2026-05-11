import json
import sqlite3
from datetime import datetime

DB_PATH = None


def init_db(db_path: str):
    global DB_PATH
    DB_PATH = db_path
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS sessions (
            id TEXT PRIMARY KEY,
            data TEXT NOT NULL,
            created_at TEXT DEFAULT (datetime('now')),
            updated_at TEXT DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
    """)
    conn.commit()
    conn.close()


def _conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c


def save_session(session_id: str, data: dict):
    conn = _conn()
    try:
        conn.execute(
            "INSERT INTO sessions (id, data, updated_at) VALUES (?, ?, datetime('now')) "
            "ON CONFLICT(id) DO UPDATE SET data=excluded.data, updated_at=datetime('now')",
            (session_id, json.dumps(data, ensure_ascii=False)),
        )
        conn.commit()
    finally:
        conn.close()


def load_session(session_id: str) -> dict | None:
    conn = _conn()
    try:
        row = conn.execute("SELECT data FROM sessions WHERE id=?", (session_id,)).fetchone()
        return json.loads(row[0]) if row else None
    finally:
        conn.close()


def delete_session(session_id: str):
    conn = _conn()
    try:
        conn.execute("DELETE FROM sessions WHERE id=?", (session_id,))
        conn.commit()
    finally:
        conn.close()


def list_sessions() -> list[dict]:
    conn = _conn()
    try:
        rows = conn.execute(
            "SELECT id, data, updated_at FROM sessions ORDER BY updated_at DESC"
        ).fetchall()
        result = []
        for row in rows:
            try:
                data = json.loads(row["data"])
                history = data.get("history", [])
                preview = ""
                for h in reversed(history):
                    if h["role"] == "user":
                        preview = h["content"][:80]
                        break
                result.append({
                    "id": row["id"],
                    "preview": preview,
                    "messages": len(history),
                    "modified": datetime.fromisoformat(row["updated_at"]).timestamp(),
                })
            except Exception:
                continue
        return result
    finally:
        conn.close()


def get_setting(key: str, default: str | None = None) -> str | None:
    conn = _conn()
    try:
        row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row[0] if row else default
    finally:
        conn.close()


def set_setting(key: str, value: str):
    conn = _conn()
    try:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
        conn.commit()
    finally:
        conn.close()

"""SQLite persistent conversation history store for SYNA (ChatGPT-style threads)."""

from __future__ import annotations

import json
import re
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from syna.core.logger import get_logger
from syna.core.paths import DATA_DIR, ensure_data_dirs

log = get_logger("memory.history_db")

HISTORY_DB_PATH = DATA_DIR / "syna_history.db"


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def generate_title_from_text(text: str, max_len: int = 44) -> str:
    """Create a clean, readable conversation title from the first user message."""
    clean = re.sub(r"\s+", " ", text.strip())
    clean = re.sub(r"^(?:hey\s+syna[,!\s]*|hi\s+syna[,!\s]*|syna[,!\s]*)", "", clean, flags=re.IGNORECASE).strip()
    if not clean:
        return "New Chat"
    # Remove trailing question mark/period noise only when truncating
    if len(clean) <= max_len:
        return clean[0].upper() + clean[1:]
    cut = clean[:max_len].rsplit(" ", 1)[0].rstrip(",.;:-")
    if len(cut) < 12:
        cut = clean[:max_len].rstrip()
    return (cut[0].upper() + cut[1:]) + "…"


class ConversationHistoryDB:
    """Thread-safe SQLite database storing separate conversations & messages."""

    def __init__(self, db_path: Path = HISTORY_DB_PATH) -> None:
        self.db_path = db_path
        self._lock = threading.RLock()
        ensure_data_dirs()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    conversation_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    meta_json TEXT,
                    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_messages_conv
                    ON messages(conversation_id, id);
                CREATE INDEX IF NOT EXISTS idx_conversations_updated
                    ON conversations(updated_at DESC);
                """
            )

    def create_conversation(self, title: str = "New Chat", conv_id: Optional[str] = None) -> str:
        """Create a brand-new conversation with a unique ID and return it."""
        cid = conv_id or uuid.uuid4().hex
        now = _now_iso()
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO conversations (id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (cid, title.strip() or "New Chat", now, now),
            )
        return cid

    def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        meta: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Persist a single message immediately and auto-title from first user message."""
        now = _now_iso()
        meta_json = json.dumps(meta, ensure_ascii=False) if meta else None
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT id, title FROM conversations WHERE id = ?",
                (conversation_id,),
            ).fetchone()
            if row is None:
                auto_title = generate_title_from_text(content) if role == "user" else "New Chat"
                conn.execute(
                    "INSERT INTO conversations (id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
                    (conversation_id, auto_title, now, now),
                )
            elif role == "user" and row["title"] in ("", "New Chat"):
                conn.execute(
                    "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
                    (generate_title_from_text(content), now, conversation_id),
                )
            else:
                conn.execute(
                    "UPDATE conversations SET updated_at = ? WHERE id = ?",
                    (now, conversation_id),
                )

            cur = conn.execute(
                """
                INSERT INTO messages (conversation_id, role, content, timestamp, meta_json)
                VALUES (?, ?, ?, ?, ?)
                """,
                (conversation_id, role, content, now, meta_json),
            )
            msg_id = int(cur.lastrowid)
        return {
            "id": msg_id,
            "conversation_id": conversation_id,
            "role": role,
            "content": content,
            "timestamp": now,
        }

    def list_conversations(self, search: str = "", limit: int = 200) -> List[Dict[str, Any]]:
        """List saved conversations ordered newest-first, optionally filtering by title/content."""
        q = search.strip().lower()
        with self._lock, self._connect() as conn:
            if not q:
                rows = conn.execute(
                    """
                    SELECT c.id, c.title, c.created_at, c.updated_at,
                           COUNT(m.id) AS message_count
                    FROM conversations c
                    LEFT JOIN messages m ON m.conversation_id = c.id
                    GROUP BY c.id
                    HAVING message_count > 0
                    ORDER BY c.updated_at DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
            else:
                like = f"%{q}%"
                rows = conn.execute(
                    """
                    SELECT c.id, c.title, c.created_at, c.updated_at,
                           COUNT(m.id) AS message_count
                    FROM conversations c
                    LEFT JOIN messages m ON m.conversation_id = c.id
                    WHERE LOWER(c.title) LIKE ?
                       OR EXISTS (
                           SELECT 1 FROM messages m2
                           WHERE m2.conversation_id = c.id
                             AND LOWER(m2.content) LIKE ?
                       )
                    GROUP BY c.id
                    HAVING message_count > 0
                    ORDER BY c.updated_at DESC
                    LIMIT ?
                    """,
                    (like, like, limit),
                ).fetchall()
        return [dict(r) for r in rows]

    def get_conversation(self, conversation_id: str) -> Optional[Dict[str, Any]]:
        """Fetch conversation metadata by ID."""
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT id, title, created_at, updated_at FROM conversations WHERE id = ?",
                (conversation_id,),
            ).fetchone()
        return dict(row) if row else None

    def get_messages(self, conversation_id: str, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        """Return ordered messages for a single conversation."""
        with self._lock, self._connect() as conn:
            if limit is not None and limit > 0:
                rows = conn.execute(
                    """
                    SELECT id, conversation_id, role, content, timestamp, meta_json
                    FROM (
                        SELECT id, conversation_id, role, content, timestamp, meta_json
                        FROM messages
                        WHERE conversation_id = ?
                        ORDER BY id DESC
                        LIMIT ?
                    ) sub
                    ORDER BY id ASC
                    """,
                    (conversation_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT id, conversation_id, role, content, timestamp, meta_json
                    FROM messages
                    WHERE conversation_id = ?
                    ORDER BY id ASC
                    """,
                    (conversation_id,),
                ).fetchall()

        results: List[Dict[str, Any]] = []
        for r in rows:
            item = dict(r)
            if item.get("meta_json"):
                try:
                    item["meta"] = json.loads(item["meta_json"])
                except json.JSONDecodeError:
                    item["meta"] = {}
            results.append(item)
        return results

    def rename_conversation(self, conversation_id: str, new_title: str) -> None:
        clean = new_title.strip()
        if not clean:
            return
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
                (clean, _now_iso(), conversation_id),
            )

    def delete_conversation(self, conversation_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
            return cur.rowcount > 0

    def delete_empty_conversations(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                DELETE FROM conversations
                WHERE id NOT IN (SELECT DISTINCT conversation_id FROM messages)
                """
            )

    def clear_all(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM messages")
            conn.execute("DELETE FROM conversations")

"""Lightweight JSON persistent memory and conversation store."""

from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from syna.config import atomic_write_json
from syna.core.logger import get_logger
from syna.core.paths import CONVERSATIONS_PATH, MEMORY_PATH, ensure_data_dirs

log = get_logger("memory")


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


class MemoryStore:
    """Thread-safe JSON store for user preferences, facts, and conversations.

    Intentionally avoids heavy databases in v1 while keeping clean APIs so a
    vector/SQLite backend can replace it later if desired.
    """

    def __init__(
        self,
        memory_path: Path = MEMORY_PATH,
        conversations_path: Path = CONVERSATIONS_PATH,
        max_persisted_messages: int = 200,
    ) -> None:
        self._lock = threading.RLock()
        self.memory_path = memory_path
        self.conversations_path = conversations_path
        self.max_persisted_messages = max_persisted_messages

        self._memory: Dict[str, Any] = {
            "preferences": {},
            "facts": {},
            "updated_at": _now_iso(),
        }
        self._messages: List[Dict[str, Any]] = []
        self._load()

    def _load(self) -> None:
        ensure_data_dirs()
        with self._lock:
            if self.memory_path.exists():
                try:
                    data = json.loads(self.memory_path.read_text(encoding="utf-8"))
                    if isinstance(data, dict):
                        self._memory["preferences"] = dict(data.get("preferences", {}))
                        self._memory["facts"] = dict(data.get("facts", {}))
                        self._memory["updated_at"] = data.get("updated_at", _now_iso())
                except Exception as exc:
                    log.warning("Failed to load memory.json, resetting: %s", exc)
            else:
                self._save_memory()

            if self.conversations_path.exists():
                try:
                    data = json.loads(
                        self.conversations_path.read_text(encoding="utf-8")
                    )
                    if isinstance(data, dict) and isinstance(data.get("messages"), list):
                        self._messages = list(data["messages"])
                    elif isinstance(data, list):
                        self._messages = list(data)
                except Exception as exc:
                    log.warning("Failed to load conversations.json: %s", exc)
            else:
                self._save_conversations()

    def _save_memory(self) -> None:
        self._memory["updated_at"] = _now_iso()
        atomic_write_json(self.memory_path, self._memory)

    def _save_conversations(self) -> None:
        trimmed = self._messages[-self.max_persisted_messages :]
        self._messages = trimmed
        atomic_write_json(
            self.conversations_path,
            {"updated_at": _now_iso(), "messages": trimmed},
        )

    # ------------------------------------------------------------------
    # Preferences & Facts
    # ------------------------------------------------------------------
    def remember(self, key: str, value: str, category: str = "general") -> Dict[str, Any]:
        """Store or update a preference or fact."""
        clean_key = key.strip().lower().replace(" ", "_")
        if not clean_key:
            raise ValueError("Memory key cannot be empty")
        entry = {
            "key": clean_key,
            "value": str(value).strip(),
            "category": (category or "general").strip().lower(),
            "updated_at": _now_iso(),
        }
        with self._lock:
            target = (
                self._memory["preferences"]
                if entry["category"] in ("preference", "preferences", "pref")
                else self._memory["facts"]
            )
            target[clean_key] = entry
            self._save_memory()
        return entry

    def forget(self, key: str) -> bool:
        """Delete a remembered key from preferences or facts."""
        clean_key = key.strip().lower().replace(" ", "_")
        removed = False
        with self._lock:
            for bucket in ("preferences", "facts"):
                if clean_key in self._memory[bucket]:
                    del self._memory[bucket][clean_key]
                    removed = True
            if removed:
                self._save_memory()
        return removed

    def list_all(self) -> List[Dict[str, Any]]:
        """Return all stored preferences and facts."""
        with self._lock:
            items: List[Dict[str, Any]] = []
            for bucket in ("preferences", "facts"):
                for entry in self._memory[bucket].values():
                    if isinstance(entry, dict):
                        items.append(dict(entry))
            items.sort(key=lambda x: x.get("updated_at", ""), reverse=True)
            return items

    def search(self, query: str) -> List[Dict[str, Any]]:
        """Search memories by substring across key, value, and category."""
        q = query.strip().lower()
        items = self.list_all()
        if not q:
            return items
        return [
            item
            for item in items
            if q in item.get("key", "").lower()
            or q in item.get("value", "").lower()
            or q in item.get("category", "").lower()
        ]

    def format_for_prompt(self, max_items: int = 20) -> str:
        """Format memories concisely for inclusion in SYNA's system prompt."""
        items = self.list_all()[:max_items]
        if not items:
            return "No saved user memories yet."
        lines = []
        for item in items:
            cat = item.get("category", "general")
            lines.append(f"- [{cat}] {item.get('key')}: {item.get('value')}")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Conversation History
    # ------------------------------------------------------------------
    def add_message(
        self,
        role: str,
        content: str,
        meta: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Append a message to persistent conversation history."""
        record: Dict[str, Any] = {
            "role": role,
            "content": content,
            "timestamp": _now_iso(),
        }
        if meta:
            record["meta"] = meta
        with self._lock:
            self._messages.append(record)
            self._save_conversations()
        return record

    def get_recent_messages(self, limit: int = 24) -> List[Dict[str, Any]]:
        """Return the most recent user/assistant chat messages."""
        with self._lock:
            return [
                dict(m)
                for m in self._messages[-limit:]
                if m.get("role") in ("user", "assistant")
            ]

    def get_all_messages(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [dict(m) for m in self._messages]

    def search_conversations(self, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        """Search past chat messages."""
        q = query.strip().lower()
        if not q:
            return []
        with self._lock:
            hits = [
                dict(m)
                for m in reversed(self._messages)
                if q in str(m.get("content", "")).lower()
            ]
        return hits[:limit]

    def clear_conversations(self) -> None:
        with self._lock:
            self._messages = []
            self._save_conversations()

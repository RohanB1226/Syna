"""Memory tools allowing SYNA to remember, recall, and forget user information."""

from __future__ import annotations

from typing import Any, Dict

from syna.memory.store import MemoryStore
from syna.tools.base import ToolRegistry, ToolResult, ToolSpec


def register_memory_tools(registry: ToolRegistry, memory: MemoryStore) -> None:
    """Register persistent memory management tools."""

    def handle_remember(args: Dict[str, Any]) -> ToolResult:
        key = str(args.get("key", "")).strip()
        value = str(args.get("value", "")).strip()
        category = str(args.get("category", "preference")).strip() or "preference"
        if not key or not value:
            return ToolResult(False, "Both 'key' and 'value' are required to save a memory.")
        entry = memory.remember(key, value, category)
        return ToolResult(
            True,
            f"Remembered [{entry['category']}] {entry['key']} = {entry['value']}.",
            entry,
        )

    def handle_recall(args: Dict[str, Any]) -> ToolResult:
        query = str(args.get("query", "")).strip()
        items = memory.search(query)
        return ToolResult(
            True,
            f"Found {len(items)} saved memory item(s).",
            {"memories": items[:25]},
        )

    def handle_forget(args: Dict[str, Any]) -> ToolResult:
        key = str(args.get("key", "")).strip()
        if not key:
            return ToolResult(False, "Please specify the memory key to forget.")
        ok = memory.forget(key)
        return ToolResult(
            ok,
            f"Forgot '{key}'." if ok else f"I didn't have anything saved under '{key}'.",
        )

    def handle_list(_args: Dict[str, Any]) -> ToolResult:
        items = memory.list_all()
        return ToolResult(
            True,
            f"You have {len(items)} saved memory item(s).",
            {"memories": items},
        )

    registry.register(ToolSpec(
        name="remember_fact",
        description="Save a user preference, habit, or important fact to persistent memory so SYNA remembers it in future sessions.",
        parameters={
            "type": "object",
            "properties": {
                "key": {"type": "string", "description": "Short snake_case label, e.g. 'favorite_browser' or 'user_name'."},
                "value": {"type": "string", "description": "The information to remember."},
                "category": {
                    "type": "string",
                    "enum": ["preference", "personal", "work", "general"],
                    "description": "Category for organizing memory.",
                },
            },
            "required": ["key", "value"],
        },
        handler=handle_remember,
        category="memory",
    ))

    registry.register(ToolSpec(
        name="recall_memories",
        description="Search SYNA's persistent memory for previously saved preferences or facts.",
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Keyword to search in saved memories."},
            },
        },
        handler=handle_recall,
        category="memory",
    ))

    registry.register(ToolSpec(
        name="forget_memory",
        description="Remove a previously saved preference or fact by key.",
        parameters={
            "type": "object",
            "properties": {"key": {"type": "string", "description": "Memory key to remove."}},
            "required": ["key"],
        },
        handler=handle_forget,
        category="memory",
    ))

    registry.register(ToolSpec(
        name="list_memories",
        description="List all saved user preferences and facts.",
        parameters={"type": "object", "properties": {}},
        handler=handle_list,
        category="memory",
    ))

"""Compact, crisp system prompt for fast local llama3.2:3b inference."""

from __future__ import annotations

from datetime import datetime

from syna.config import SynaConfig
from syna.core.paths import get_user_folders
from syna.memory.store import MemoryStore


def build_system_prompt(config: SynaConfig, memory: MemoryStore) -> str:
    """Build a concise system prompt so local 3B prefill stays super fast."""
    now = datetime.now().strftime("%a %d %b %Y, %I:%M %p")
    folders = get_user_folders()
    memories = memory.format_for_prompt(max_items=10)
    user_line = f"User: {config.user_name}." if config.user_name else ""
    extra = config.extra_instructions.strip()
    extra_block = f"\nNotes: {extra}" if extra else ""

    return (
        "You are SYNA, a warm, clever, concise Windows desktop AI cat assistant. "
        "Keep replies short and helpful. Use tools when asked to perform actions — never claim an action succeeded unless a tool confirmed it. "
        "Use `open_folder` to open Downloads/Desktop/Documents in Explorer (NOT `list_directory`, which only reads filenames as text). "
        "To organise Downloads, call `plan_folder_organization` first, summarize, then ask before `apply_folder_organization`.\n"
        f"Now: {now} | Downloads: {folders['downloads']} | Docs: {folders['documents']} | Desktop: {folders['desktop']}\n"
        f"{user_line}\n"
        f"Memories:\n{memories}{extra_block}"
    ).strip()

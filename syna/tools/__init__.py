"""Tool registry factory for SYNA."""

from __future__ import annotations

from typing import Callable, Optional

from syna.config import SynaConfig
from syna.memory.store import MemoryStore
from syna.tools.base import ConfirmationPreview, ToolRegistry, ToolResult, ToolSpec
from syna.tools.browser import register_browser_tools
from syna.tools.computer import register_computer_tools
from syna.tools.files import register_file_tools
from syna.tools.memory_tools import register_memory_tools
from syna.tools.screen import register_screen_tools

__all__ = [
    "ConfirmationPreview",
    "ToolRegistry",
    "ToolResult",
    "ToolSpec",
    "build_default_registry",
]


def build_default_registry(
    config: SynaConfig,
    memory: MemoryStore,
    screenshot_callback: Optional[Callable[[], Optional[str]]] = None,
) -> ToolRegistry:
    """Create and populate the default SYNA tool registry."""
    registry = ToolRegistry()
    register_computer_tools(registry, config)
    register_file_tools(registry, config)
    register_browser_tools(registry)
    register_screen_tools(registry, config, screenshot_callback=screenshot_callback)
    register_memory_tools(registry, memory)
    return registry

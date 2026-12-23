"""Privacy-first screen awareness module (no continuous recording)."""

from __future__ import annotations

import ctypes
import os
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, Callable, Dict, Optional

from syna.config import SynaConfig
from syna.core.paths import SCREENSHOTS_DIR, ensure_data_dirs
from syna.tools.base import ConfirmationPreview, ToolRegistry, ToolResult, ToolSpec
from syna.tools.computer import enum_visible_windows


def get_active_window_info() -> Dict[str, Any]:
    """Return title and PID of the currently focused desktop window."""
    if os.name != "nt":
        return {"title": "", "pid": 0}
    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return {"title": "", "pid": 0}
    length = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(max(length + 1, 2))
    user32.GetWindowTextW(hwnd, buf, max(length + 1, 2))
    pid = ctypes.c_ulong()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return {"hwnd": int(hwnd), "title": buf.value.strip(), "pid": int(pid.value)}


class OCRProvider(ABC):
    """Future interface for pluggable local OCR (e.g. Windows OCR / Tesseract)."""

    @abstractmethod
    def extract_text(self, image_path: str) -> str:
        raise NotImplementedError


class VisionAnalyzer(ABC):
    """Future interface for multimodal vision models (e.g. llama3.2-vision / llava)."""

    @abstractmethod
    def describe_screen(self, image_path: str, prompt: str) -> str:
        raise NotImplementedError


def register_screen_tools(
    registry: ToolRegistry,
    config: SynaConfig,
    screenshot_callback: Optional[Callable[[], Optional[str]]] = None,
) -> None:
    """Register transparent, on-demand screen awareness tools."""

    def handle_active_window(_args: Dict[str, Any]) -> ToolResult:
        info = get_active_window_info()
        title = info.get("title") or "Unknown window"
        return ToolResult(True, f"Active window: {title}", info)

    def handle_list_windows(_args: Dict[str, Any]) -> ToolResult:
        wins = enum_visible_windows()
        return ToolResult(
            True,
            f"{len(wins)} visible window(s) found.",
            {"windows": [{"title": w["title"], "process": w["process"]} for w in wins[:25]]},
        )

    def confirm_screenshot(_args: Dict[str, Any]) -> Optional[ConfirmationPreview]:
        if not config.confirm_screenshots:
            return None
        return ConfirmationPreview(
            title="Capture a single screenshot?",
            details=(
                "SYNA never records your screen continuously. Approve to capture "
                "one snapshot saved locally under data/screenshots/."
            ),
            items=[str(SCREENSHOTS_DIR)],
        )

    def handle_capture_screenshot(_args: Dict[str, Any]) -> ToolResult:
        ensure_data_dirs()
        if screenshot_callback is not None:
            saved = screenshot_callback()
            if saved:
                return ToolResult(
                    True,
                    f"Captured screenshot to '{saved}'.",
                    {"path": saved, "note": "Local OCR/vision plugin can analyze this image once configured."},
                )
            return ToolResult(False, "Screenshot capture failed.")
        # Fallback if invoked outside Qt GUI thread
        try:
            from PySide6.QtGui import QGuiApplication

            screen = QGuiApplication.primaryScreen()
            if screen is None:
                return ToolResult(False, "No display screen available.")
            pixmap = screen.grabWindow(0)
            out_path = SCREENSHOTS_DIR / f"syna_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
            ok = pixmap.save(str(out_path), "PNG")
            if ok:
                return ToolResult(
                    True,
                    f"Captured screenshot ({pixmap.width()}x{pixmap.height()}) to '{out_path.name}'.",
                    {"path": str(out_path), "width": pixmap.width(), "height": pixmap.height()},
                )
            return ToolResult(False, "Failed to save screenshot PNG.")
        except Exception as exc:
            return ToolResult(False, f"Screenshot capture unavailable: {exc}", error=str(exc))

    registry.register(ToolSpec(
        name="get_active_window",
        description="Check the title of the currently focused desktop window.",
        parameters={"type": "object", "properties": {}},
        handler=handle_active_window,
        category="screen",
    ))

    registry.register(ToolSpec(
        name="capture_screenshot",
        description="Capture a single on-demand screenshot saved locally under data/screenshots/. Requires explicit user permission.",
        parameters={"type": "object", "properties": {}},
        handler=handle_capture_screenshot,
        category="screen",
        risk_level="confirm",
        confirm_builder=confirm_screenshot,
    ))

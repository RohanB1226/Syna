"""Main controller wiring SYNA's persistent desktop cat, ChatGPT-style history, AI brain, voice & tray."""

from __future__ import annotations

import threading
from datetime import datetime
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QMetaObject, QObject, Qt, QThread, QTimer, Signal, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication

from syna.brain.agent import AgentWorker
from syna.brain.ollama_client import OllamaClient, OllamaStatus
from syna.config import load_config, save_config
from syna.core.logger import get_logger
from syna.core.paths import SCREENSHOTS_DIR, ensure_data_dirs
from syna.core.startup import is_startup_enabled, set_startup_enabled
from syna.memory import ConversationHistoryDB, MemoryStore
from syna.tools import build_default_registry
from syna.ui.cat_widget import CatWidget
from syna.ui.chat_window import ChatWindow
from syna.ui.settings_dialog import SettingsDialog
from syna.ui.theme import MAIN_QSS, build_cat_icon
from syna.ui.tray import SynaTray
from syna.voice.engine import VoiceManager

log = get_logger("app")


class _ScreenshotBridge(QObject):
    """Safely captures a single screenshot on the Qt GUI thread."""

    def __init__(self) -> None:
        super().__init__()
        self._last_path: Optional[str] = None

    @Slot()
    def _capture_on_gui_thread(self) -> None:
        ensure_data_dirs()
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            self._last_path = None
            return
        pixmap = screen.grabWindow(0)
        out = SCREENSHOTS_DIR / f"syna_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        self._last_path = str(out) if pixmap.save(str(out), "PNG") else None

    def capture(self) -> Optional[str]:
        if QThread.currentThread() == self.thread():
            self._capture_on_gui_thread()
        else:
            QMetaObject.invokeMethod(
                self,
                "_capture_on_gui_thread",
                Qt.ConnectionType.BlockingQueuedConnection,
            )
        return self._last_path


class SynaApp(QObject):
    """Top-level controller managing SYNA's persistent desktop presence & SQLite chat history."""

    _health_checked = Signal(object)

    def __init__(self, qt_app: QApplication) -> None:
        super().__init__()
        self.qt_app = qt_app
        ensure_data_dirs()

        self.config = load_config()
        self.memory = MemoryStore()
        self.history_db = ConversationHistoryDB()
        self._screenshot_bridge = _ScreenshotBridge()
        self.registry = build_default_registry(
            self.config,
            self.memory,
            screenshot_callback=self._screenshot_bridge.capture,
        )
        self.voice = VoiceManager(config=self.config, parent=self)

        # Active conversation state (kept strictly separate from archived History!)
        self._active_conv_id: Optional[str] = None
        self._session_messages: List[Dict[str, Any]] = []
        self._worker: Optional[AgentWorker] = None
        self._ollama_online = False
        self._ollama_warmed = False

        # Ensure Windows login startup preference is synced cleanly
        actual_startup = is_startup_enabled()
        if self.config.start_with_windows and not actual_startup:
            ok, _ = set_startup_enabled(True)
            actual_startup = ok
        elif not self.config.start_with_windows and actual_startup:
            set_startup_enabled(False)
            actual_startup = False

        # Styling & app icon
        self.qt_app.setStyleSheet(MAIN_QSS)
        self.qt_app.setWindowIcon(build_cat_icon(64))
        self.qt_app.setQuitOnLastWindowClosed(False)

        # UI components
        self.cat = CatWidget(self.config)
        self.chat = ChatWindow(self.config)
        self.tray = SynaTray(startup_enabled=actual_startup, parent=self)

        # Background Ollama auto-reconnect timer (checks every 15s while offline)
        self._reconnect_timer = QTimer(self)
        self._reconnect_timer.setInterval(15000)
        self._reconnect_timer.timeout.connect(self._maybe_reconnect_ollama)

        self._connect_signals()

    def _connect_signals(self) -> None:
        # Cat interactions
        self.cat.clicked.connect(self.toggle_chat)
        self.cat.open_chat_requested.connect(self.open_chat)
        self.cat.open_settings_requested.connect(self.open_settings)
        self.cat.open_voice_settings_requested.connect(lambda: self.open_settings(initial_tab=1))
        self.cat.quit_requested.connect(self.quit)
        self.cat.position_changed.connect(self._on_cat_moved)

        # Chat interactions & ChatGPT-style history
        self.chat.message_submitted.connect(self._on_user_message)
        self.chat.cancel_requested.connect(self._on_cancel_request)
        self.chat.confirmation_decided.connect(self._on_confirm_decided)
        self.chat.settings_requested.connect(self.open_settings)
        self.chat.tts_toggled.connect(self._on_tts_toggled)
        self.chat.chat_closed.connect(self._on_chat_closed)
        self.chat.new_chat_requested.connect(self.start_new_conversation)
        self.chat.history_open_requested.connect(self._refresh_history_list)
        self.chat.conversation_selected.connect(self._open_saved_conversation)
        self.chat.conversation_delete_requested.connect(self._delete_saved_conversation)
        self.chat.clear_all_history_requested.connect(self._clear_all_history)

        # Voice <-> Character coordination
        self.voice.speaking_changed.connect(self._on_speaking_changed)
        self.voice.listening_changed.connect(self._on_listening_changed)
        self.voice.voice_notice.connect(lambda msg: self.chat.add_message("system", msg))
        self.voice.transcript_ready.connect(self._on_user_message)

        # System Tray controls
        self.tray.show_syna.connect(self._show_syna)
        self.tray.hide_syna.connect(self._hide_syna)
        self.tray.open_chat.connect(self.open_chat)
        self.tray.open_settings.connect(self.open_settings)
        self.tray.startup_toggled.connect(self._on_startup_toggled)
        self.tray.exit_syna.connect(self.quit)

        # Background Ollama health result
        self._health_checked.connect(self._apply_health_status)

    def start(self) -> None:
        """Show desktop cat immediately without waiting for Ollama."""
        self.cat.show()
        self.tray.show()
        self.cat.show_bubble("Hey! I'm SYNA ✨\nClick me to chat!", duration_ms=4000)
        self.check_ollama_async()
        self._reconnect_timer.start()
        log.info("SYNA started successfully (persistent desktop presence active).")

    # ------------------------------------------------------------------
    # Ollama Health & Auto-Reconnect
    # ------------------------------------------------------------------
    def _maybe_reconnect_ollama(self) -> None:
        if not self._ollama_online:
            self.check_ollama_async()

    def check_ollama_async(self) -> None:
        def _run() -> None:
            client = OllamaClient(self.config)
            status = client.check_health()
            self._health_checked.emit(status)
            if status.reachable and status.model_available and not self._ollama_warmed:
                self._ollama_warmed = True
                client.warmup()

        threading.Thread(target=_run, daemon=True).start()

    def _apply_health_status(self, status: OllamaStatus) -> None:
        if status.reachable and status.model_available:
            self._ollama_online = True
            self.chat.set_connection_status(True, "Online")
        elif status.reachable:
            self._ollama_online = False
            self.chat.set_connection_status(False, f"Model missing")
        else:
            self._ollama_online = False
            self.chat.set_connection_status(False, "Offline")

    # ------------------------------------------------------------------
    # ChatGPT-Style Active Chat & SQLite History Lifecycle
    # ------------------------------------------------------------------
    def start_new_conversation(self) -> None:
        """Reset UI & context to a completely empty fresh conversation."""
        self._active_conv_id = None
        self._session_messages = []
        self.chat.clear_messages()
        self.chat.set_viewing_saved_banner(None)
        self.chat.show_chat_view()

    def _on_chat_closed(self) -> None:
        """Every time chat closes: ensure saved, clear UI, reset context, keep cat alive!"""
        self.voice.stop_speaking()
        # Any pending worker is stopped cleanly so replies don't leak into next chat
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
        # Conversations are saved incrementally on every message; clear active view & context
        self._active_conv_id = None
        self._session_messages = []
        self.chat.clear_messages()
        self.chat.set_busy(False)
        self.cat.set_state("idle", locked=False, allow_wake=False)
        self.chat.avatar.set_state("idle")
        # Desktop cat stays visible and animated!
        log.debug("Chat closed: active conversation saved & reset to empty.")

    def _ensure_active_conv_id(self) -> str:
        if not self._active_conv_id:
            self._active_conv_id = self.history_db.create_conversation("New Chat")
        return self._active_conv_id

    def _refresh_history_list(self, search_query: str = "") -> None:
        convs = self.history_db.list_conversations(search=search_query)
        self.chat.populate_history(convs)

    def _open_saved_conversation(self, conv_id: str) -> None:
        conv = self.history_db.get_conversation(conv_id)
        if conv is None:
            return
        msgs = self.history_db.get_messages(conv_id)
        self._active_conv_id = conv_id
        self._session_messages = [
            {"role": m["role"], "content": m["content"]}
            for m in msgs
            if m.get("role") in ("user", "assistant")
        ]
        self.chat.clear_messages()
        for m in msgs:
            self.chat.add_message(m.get("role", "assistant"), m.get("content", ""))
        self.chat.set_viewing_saved_banner(conv.get("title", "Saved Chat"))
        self.chat.show_chat_view()

    def _delete_saved_conversation(self, conv_id: str) -> None:
        self.history_db.delete_conversation(conv_id)
        if self._active_conv_id == conv_id:
            self.start_new_conversation()
        self._refresh_history_list(self.chat.search_history.text())

    def _clear_all_history(self) -> None:
        self.history_db.clear_all()
        self.start_new_conversation()
        self._refresh_history_list("")

    # ------------------------------------------------------------------
    # Desktop Window & Tray Controls
    # ------------------------------------------------------------------
    def _show_syna(self) -> None:
        self.cat.show()
        self.cat.raise_()
        self.cat.set_state("happy", revert_after=1.8, allow_wake=False)
        self.cat.show_bubble("Right here! ✨", duration_ms=1800)

    def _hide_syna(self) -> None:
        self.cat.bubble.hide()
        self.cat.hide()

    def open_chat(self) -> None:
        """Open chat cleanly; starts completely empty when previously closed."""
        self.cat.show()
        self.cat.mark_interaction()
        if not self.chat.isVisible():
            self.start_new_conversation()
            self.chat.show_near(self.cat.geometry())
        else:
            self.chat.raise_()
            self.chat.activateWindow()
        self.check_ollama_async()

    def toggle_chat(self) -> None:
        if self.chat.isVisible():
            self.chat.close_and_reset()
        else:
            self.open_chat()

    def open_settings(self, initial_tab: int = 0) -> None:
        dlg = SettingsDialog(
            self.config,
            self.memory,
            voice=self.voice,
            initial_tab=initial_tab,
            parent=self.chat if self.chat.isVisible() else None,
        )
        dlg.config_saved.connect(self._on_config_saved)
        dlg.history_cleared.connect(self._clear_all_history)
        dlg.exec()

    def _on_cat_moved(self, x: int, y: int) -> None:
        self.config.cat_pos_x = x
        self.config.cat_pos_y = y
        save_config(self.config)

    def _on_startup_toggled(self, enabled: bool) -> None:
        ok, msg = set_startup_enabled(enabled)
        if ok:
            self.config.start_with_windows = enabled
            save_config(self.config)
            self.tray.set_startup_checked(enabled)
            self.cat.show_bubble(
                "I'll start with Windows!" if enabled else "Startup disabled.",
                duration_ms=2600,
            )
        else:
            self.tray.set_startup_checked(not enabled)
            self.cat.show_bubble(msg, duration_ms=3200)

    def _on_config_saved(self) -> None:
        set_startup_enabled(self.config.start_with_windows)
        self.tray.set_startup_checked(is_startup_enabled())
        save_config(self.config)
        self.cat.apply_config(self.config)
        self.voice.apply_config(self.config)
        self.chat.update_tts_icon(self.config.tts_enabled)
        self._ollama_warmed = False
        self.check_ollama_async()
        self.cat.show_bubble("Settings updated! ✨", duration_ms=2000)

    def _on_tts_toggled(self, enabled: bool) -> None:
        self.voice.enabled = enabled
        if not enabled:
            self.voice.stop_speaking()
        save_config(self.config)

    # ------------------------------------------------------------------
    # Voice <-> Animation Coordination
    # ------------------------------------------------------------------
    def _on_speaking_changed(self, speaking: bool) -> None:
        if speaking:
            self.cat.set_state("talking", locked=True, allow_wake=False)
            self.chat.avatar.set_state("happy")
        else:
            if self.cat.state == "talking":
                self.cat.set_state("idle", locked=False, allow_wake=False)
            self.chat.avatar.set_state("idle")

    def _on_listening_changed(self, listening: bool) -> None:
        if listening:
            self.voice.stop_speaking()
            self.cat.set_state("curious", locked=True)
            self.cat.show_bubble("Listening...", duration_ms=0)
        elif self.cat.state == "curious":
            self.cat.set_state("idle", locked=False, allow_wake=False)
            self.cat.bubble.hide()

    # ------------------------------------------------------------------
    # AI Agent Turn Lifecycle (Auto-Saves Every Message to SQLite)
    # ------------------------------------------------------------------
    def _on_user_message(self, text: str) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        self.voice.stop_speaking()
        self.cat.mark_interaction()

        conv_id = self._ensure_active_conv_id()
        # Persist immediately so messages are safe even across power loss
        self.history_db.add_message(conv_id, "user", text)
        self._session_messages.append({"role": "user", "content": text})

        self.chat.add_message("user", text)
        self.chat.set_busy(True, "Thinking...")
        self.cat.set_state("thinking", locked=True)
        self.chat.avatar.set_state("thinking")
        self.cat.show_bubble("Thinking...", duration_ms=0)

        # Keep snapshot of which conversation this worker belongs to
        self._worker_conv_id = conv_id
        worker = AgentWorker(
            text,
            self.config,
            self.memory,
            self.registry,
            session_history=list(self._session_messages),
            parent=self,
        )
        worker.status_changed.connect(self._on_agent_status)
        worker.tool_started.connect(self._on_tool_started)
        worker.tool_finished.connect(self._on_tool_finished)
        worker.confirmation_requested.connect(self._on_confirm_requested)
        worker.stream_update.connect(self.chat.update_streaming_message)
        worker.response_ready.connect(self._on_response_ready)
        worker.error_occurred.connect(self._on_agent_error)
        worker.finished.connect(self._on_worker_finished)
        self._worker = worker
        worker.start()

    def _on_cancel_request(self) -> None:
        self.voice.stop_speaking()
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()

    def _on_agent_status(self, status_text: str) -> None:
        self.chat.update_activity(status_text)
        self.cat.show_bubble(status_text, duration_ms=0)

    def _on_tool_started(self, tool_name: str, _args: dict) -> None:
        self.chat.add_tool_chip(tool_name)
        self.cat.set_state("curious", locked=True)

    def _on_tool_finished(self, tool_name: str, success: bool, summary: str) -> None:
        if self.chat.isVisible():
            self.chat.add_tool_chip(tool_name, summary=summary, success=success)
        self.cat.set_state("thinking", locked=True)

    def _on_confirm_requested(self, req_id: str, title: str, details: str, items: list) -> None:
        if not self.chat.isVisible():
            self.chat.show_near(self.cat.geometry())
        self.cat.set_state("curious", locked=True)
        self.cat.show_bubble("Need your okay first!", duration_ms=0)
        self.chat.add_confirmation_card(req_id, title, details, items)

    def _on_confirm_decided(self, req_id: str, approved: bool) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.resolve_confirmation(req_id, approved)

    def _on_response_ready(self, reply: str) -> None:
        target_conv = getattr(self, "_worker_conv_id", None)
        if target_conv:
            self.history_db.add_message(target_conv, "assistant", reply)
        self.chat.set_busy(False)
        self.cat.bubble.hide()

        # Only display/speak if the user hasn't already closed & cleared this chat
        if target_conv and target_conv == self._active_conv_id and self.chat.isVisible():
            self._session_messages.append({"role": "assistant", "content": reply})
            self.chat.add_message("assistant", reply)
            if self.config.tts_enabled:
                self.voice.speak(reply)
            else:
                talk_secs = max(1.8, min(4.6, len(reply) / 48.0))
                self.cat.set_state("talking", locked=False, revert_after=talk_secs, allow_wake=False)
                self.chat.avatar.set_state("happy")
        else:
            self.cat.set_state("idle", locked=False, allow_wake=False)

    def _on_agent_error(self, message: str) -> None:
        self._ollama_online = False
        self.chat.set_connection_status(False, "Offline")
        self.chat.set_busy(False)
        if self.chat.isVisible():
            self.chat.add_message("system", message)
            self.cat.show_bubble("Oops — check chat window!", duration_ms=3000)
        self.cat.set_state("curious", locked=False, revert_after=3.0)
        self.chat.avatar.set_state("idle")

    def _on_worker_finished(self) -> None:
        self._worker = None
        if self.cat.state == "thinking":
            self.cat.set_state("idle", locked=False, allow_wake=False)
        self.chat.avatar.set_state("idle")

    def quit(self) -> None:
        log.info("Exiting SYNA cleanly.")
        self._reconnect_timer.stop()
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(1500)
        self.voice.stop_speaking()
        save_config(self.config)
        self.tray.hide()
        self.cat.bubble.close()
        self.chat.hide()
        self.cat.close()
        self.qt_app.quit()

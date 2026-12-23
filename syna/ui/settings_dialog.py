"""Tabbed Settings, Voice Customisation, Privacy & Persistent Memory dialog."""

from __future__ import annotations

import os
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSlider,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from syna.brain.ollama_client import OllamaClient
from syna.config import SynaConfig
from syna.core.paths import DATA_DIR
from syna.memory.store import MemoryStore
from syna.ui.theme import BG_DARK, STATUS_GREEN, STATUS_RED, TEXT_MUTED, TEXT_SECONDARY
from syna.voice import VOICE_PRESETS, VoiceManager


class SettingsDialog(QDialog):
    """Configure SYNA's AI brain, character, voice, privacy gates, and memory."""

    config_saved = Signal()
    history_cleared = Signal()

    def __init__(
        self,
        config: SynaConfig,
        memory: MemoryStore,
        voice: Optional[VoiceManager] = None,
        initial_tab: int = 0,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.config = config
        self.memory = memory
        self.voice = voice or VoiceManager(config=config, parent=self)
        self._updating_preset = False

        self.setWindowTitle("SYNA — Settings, Voice & Memory")
        self.resize(580, 520)
        self.setStyleSheet(f"QDialog {{ background-color: {BG_DARK}; }}")

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_ai_tab(), "AI Brain")
        self.tabs.addTab(self._build_voice_tab(), "Voice")
        self.tabs.addTab(self._build_character_tab(), "Character")
        self.tabs.addTab(self._build_memory_tab(), "Memory")
        self.tabs.addTab(self._build_privacy_tab(), "Privacy & Safety")
        self.tabs.setCurrentIndex(max(0, min(initial_tab, self.tabs.count() - 1)))
        root.addWidget(self.tabs, 1)

        footer = QHBoxLayout()
        btn_data = QPushButton("Open Data Folder")
        btn_data.clicked.connect(self._open_data_folder)
        footer.addWidget(btn_data)
        footer.addStretch()

        btn_cancel = QPushButton("Close")
        btn_cancel.clicked.connect(self.reject)
        btn_save = QPushButton("Save Settings")
        btn_save.setObjectName("primaryBtn")
        btn_save.clicked.connect(self._save)
        footer.addWidget(btn_cancel)
        footer.addWidget(btn_save)
        root.addLayout(footer)

    # ------------------------------------------------------------------
    # Tabs
    # ------------------------------------------------------------------
    def _build_ai_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(14, 14, 14, 14)
        form = QFormLayout()
        form.setSpacing(10)

        self.edit_url = QLineEdit(self.config.ollama_url)
        self.edit_model = QLineEdit(self.config.ollama_model)
        self.edit_user_name = QLineEdit(self.config.user_name)
        self.edit_user_name.setPlaceholderText("Optional (helps SYNA greet you personally)")

        self.spin_temp = QDoubleSpinBox()
        self.spin_temp.setRange(0.0, 1.5)
        self.spin_temp.setSingleStep(0.1)
        self.spin_temp.setValue(self.config.temperature)

        self.spin_steps = QSpinBox()
        self.spin_steps.setRange(1, 15)
        self.spin_steps.setValue(self.config.max_agent_steps)

        self.spin_timeout = QSpinBox()
        self.spin_timeout.setRange(15, 600)
        self.spin_timeout.setSuffix(" s")
        self.spin_timeout.setValue(self.config.request_timeout_seconds)

        self.edit_extra = QPlainTextEdit(self.config.extra_instructions)
        self.edit_extra.setPlaceholderText("Optional extra instructions for SYNA...")
        self.edit_extra.setFixedHeight(80)

        form.addRow("Ollama API URL:", self.edit_url)
        form.addRow("Model:", self.edit_model)
        form.addRow("Your Name:", self.edit_user_name)
        form.addRow("Temperature:", self.spin_temp)
        form.addRow("Max Agent Steps:", self.spin_steps)
        form.addRow("Request Timeout:", self.spin_timeout)
        form.addRow("Extra Instructions:", self.edit_extra)
        layout.addLayout(form)

        row = QHBoxLayout()
        btn_test = QPushButton("Test Ollama Connection")
        btn_test.clicked.connect(self._test_ollama)
        self.lbl_conn = QLabel("")
        self.lbl_conn.setWordWrap(True)
        row.addWidget(btn_test)
        row.addWidget(self.lbl_conn, 1)
        layout.addLayout(row)
        layout.addStretch()
        return tab

    def _build_voice_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        self.chk_tts = QCheckBox("Enable SYNA's speaking voice (speak replies aloud)")
        self.chk_tts.setChecked(self.config.tts_enabled)
        layout.addWidget(self.chk_tts)

        form = QFormLayout()
        form.setSpacing(11)

        # Engine selector
        self.combo_engine = QComboBox()
        for eng in self.voice.available_engines():
            label = {
                "winrt": "Windows OneCore (Offline, Recommended)",
                "sapi": "Windows SAPI Desktop (Offline)",
                "edge_tts": "Edge Neural TTS (Online)",
            }.get(eng, eng)
            self.combo_engine.addItem(label, eng)
        idx_eng = self.combo_engine.findData(self.config.tts_engine)
        if idx_eng >= 0:
            self.combo_engine.setCurrentIndex(idx_eng)
        self.combo_engine.currentIndexChanged.connect(self._populate_voices)
        form.addRow("Speech Provider:", self.combo_engine)

        # Voice selector
        self.combo_voice = QComboBox()
        self._populate_voices()
        form.addRow("Voice:", self.combo_voice)

        # Personality preset selector
        self.combo_preset = QComboBox()
        for key, preset in VOICE_PRESETS.items():
            self.combo_preset.addItem(preset.label, key)
        idx_preset = self.combo_preset.findData(self.config.tts_personality)
        if idx_preset >= 0:
            self.combo_preset.setCurrentIndex(idx_preset)
        self.combo_preset.currentIndexChanged.connect(self._on_preset_changed)
        form.addRow("Voice Personality:", self.combo_preset)

        self.lbl_preset_desc = QLabel("")
        self.lbl_preset_desc.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 11px;")
        self.lbl_preset_desc.setWordWrap(True)
        form.addRow("", self.lbl_preset_desc)

        # Speed slider (-100 to +100 -> -1.0 to +1.0)
        rate_row = QHBoxLayout()
        self.slider_rate = QSlider(Qt.Orientation.Horizontal)
        self.slider_rate.setRange(-100, 100)
        self.slider_rate.setValue(int(round(self.config.tts_rate * 100)))
        self.lbl_rate = QLabel(f"{self.slider_rate.value():+d}%")
        self.lbl_rate.setMinimumWidth(46)
        self.slider_rate.valueChanged.connect(lambda v: self._on_slider_tweaked(self.lbl_rate, f"{v:+d}%"))
        rate_row.addWidget(self.slider_rate, 1)
        rate_row.addWidget(self.lbl_rate)
        form.addRow("Speed:", rate_row)

        # Pitch slider (-100 to +100 -> -1.0 to +1.0)
        pitch_row = QHBoxLayout()
        self.slider_pitch = QSlider(Qt.Orientation.Horizontal)
        self.slider_pitch.setRange(-100, 100)
        self.slider_pitch.setValue(int(round(self.config.tts_pitch * 100)))
        self.lbl_pitch = QLabel(f"{self.slider_pitch.value():+d}%")
        self.lbl_pitch.setMinimumWidth(46)
        self.slider_pitch.valueChanged.connect(lambda v: self._on_slider_tweaked(self.lbl_pitch, f"{v:+d}%"))
        pitch_row.addWidget(self.slider_pitch, 1)
        pitch_row.addWidget(self.lbl_pitch)
        form.addRow("Pitch:", pitch_row)

        # Volume slider (0 to 100 -> 0.0 to 1.0)
        vol_row = QHBoxLayout()
        self.slider_vol = QSlider(Qt.Orientation.Horizontal)
        self.slider_vol.setRange(0, 100)
        self.slider_vol.setValue(int(round(self.config.tts_volume * 100)))
        self.lbl_vol = QLabel(f"{self.slider_vol.value()}%")
        self.lbl_vol.setMinimumWidth(46)
        self.slider_vol.valueChanged.connect(lambda v: self._on_slider_tweaked(self.lbl_vol, f"{v}%"))
        vol_row.addWidget(self.slider_vol, 1)
        vol_row.addWidget(self.lbl_vol)
        form.addRow("Volume:", vol_row)

        layout.addLayout(form)

        # Apply preset description
        self._update_preset_desc()

        # Test / Stop controls
        btn_row = QHBoxLayout()
        btn_test_voice = QPushButton("Test Voice")
        btn_test_voice.setObjectName("primaryBtn")
        btn_test_voice.clicked.connect(self._test_voice)
        btn_stop_voice = QPushButton("Stop")
        btn_stop_voice.clicked.connect(self.voice.stop_speaking)
        btn_row.addWidget(btn_test_voice)
        btn_row.addWidget(btn_stop_voice)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        note = QLabel(
            "Local offline TTS runs via PySide6 QtTextToSpeech with zero extra installs. "
            "You can install additional Windows Speech voices in Windows Settings → Time & Language → Speech, "
            "or plug in neural providers later through syna/voice/providers.py."
        )
        note.setWordWrap(True)
        note.setStyleSheet(
            f"color: {TEXT_SECONDARY}; font-size: 11px; "
            "background-color: rgba(168, 85, 247, 0.10); border-radius: 10px; padding: 9px;"
        )
        layout.addWidget(note)
        layout.addStretch()
        return tab

    def _build_character_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(14, 14, 14, 14)
        form = QFormLayout()
        form.setSpacing(12)

        scale_row = QHBoxLayout()
        self.slider_scale = QSlider(Qt.Orientation.Horizontal)
        self.slider_scale.setRange(70, 150)
        self.slider_scale.setValue(int(round(self.config.cat_scale * 100)))
        self.lbl_scale = QLabel(f"{self.slider_scale.value()}%")
        self.slider_scale.valueChanged.connect(lambda v: self.lbl_scale.setText(f"{v}%"))
        scale_row.addWidget(self.slider_scale, 1)
        scale_row.addWidget(self.lbl_scale)
        form.addRow("Cat Size:", scale_row)

        self.chk_top = QCheckBox("Keep SYNA always on top")
        self.chk_top.setChecked(self.config.always_on_top)
        form.addRow("", self.chk_top)

        self.chk_startup = QCheckBox("Start SYNA automatically with Windows")
        from syna.core.startup import is_startup_enabled
        self.chk_startup.setChecked(is_startup_enabled())
        form.addRow("", self.chk_startup)

        self.chk_wander = QCheckBox("Allow occasional idle desktop wandering")
        self.chk_wander.setChecked(self.config.idle_wandering)
        form.addRow("", self.chk_wander)

        self.chk_peek = QCheckBox("Start peeking from bottom edge")
        self.chk_peek.setChecked(self.config.start_peeking)
        form.addRow("", self.chk_peek)

        self.spin_sleep = QSpinBox()
        self.spin_sleep.setRange(0, 1800)
        self.spin_sleep.setSuffix(" s (0 = never)")
        self.spin_sleep.setValue(self.config.auto_sleep_seconds)
        form.addRow("Auto-Sleep After:", self.spin_sleep)

        note = QLabel(
            "Character PNG frames live in assets/character/<state>/ (idle, sleeping, peeking, "
            "walking, happy, curious, thinking, talking, waking_up). Swap or customize frames anytime!"
        )
        note.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 11.2px;")
        note.setWordWrap(True)

        layout.addLayout(form)
        layout.addSpacing(12)
        layout.addWidget(note)
        layout.addStretch()
        return tab

    def _build_memory_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(8)

        hint = QLabel("SYNA remembers these preferences and facts across restarts (data/memory.json).")
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {TEXT_SECONDARY}; font-size: 11.5px;")
        layout.addWidget(hint)

        self.mem_table = QTableWidget(0, 3)
        self.mem_table.setHorizontalHeaderLabels(["Key", "Value", "Category"])
        self.mem_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.mem_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.mem_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.mem_table, 1)

        add_row = QHBoxLayout()
        self.edit_mem_key = QLineEdit()
        self.edit_mem_key.setPlaceholderText("key (e.g. favorite_browser)")
        self.edit_mem_val = QLineEdit()
        self.edit_mem_val.setPlaceholderText("value (e.g. Chrome)")
        btn_add = QPushButton("Add")
        btn_add.clicked.connect(self._add_memory)
        add_row.addWidget(self.edit_mem_key, 1)
        add_row.addWidget(self.edit_mem_val, 2)
        add_row.addWidget(btn_add)
        layout.addLayout(add_row)

        btn_row = QHBoxLayout()
        btn_del = QPushButton("Delete Selected")
        btn_del.setObjectName("dangerBtn")
        btn_del.clicked.connect(self._delete_memory)
        btn_clear_hist = QPushButton("Clear Chat History")
        btn_clear_hist.setObjectName("dangerBtn")
        btn_clear_hist.clicked.connect(self._clear_history)
        btn_row.addWidget(btn_del)
        btn_row.addStretch()
        btn_row.addWidget(btn_clear_hist)
        layout.addLayout(btn_row)

        self._refresh_memory_table()
        return tab

    def _build_privacy_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        self.chk_confirm_term = QCheckBox("Ask confirmation before running terminal commands")
        self.chk_confirm_term.setChecked(self.config.confirm_terminal_commands)
        self.chk_confirm_files = QCheckBox("Ask confirmation before moving or renaming files")
        self.chk_confirm_files.setChecked(self.config.confirm_file_changes)
        self.chk_confirm_close = QCheckBox("Ask confirmation before closing applications")
        self.chk_confirm_close.setChecked(self.config.confirm_app_close)
        self.chk_confirm_shot = QCheckBox("Ask confirmation before capturing a screenshot")
        self.chk_confirm_shot.setChecked(self.config.confirm_screenshots)

        for chk in (
            self.chk_confirm_term,
            self.chk_confirm_files,
            self.chk_confirm_close,
            self.chk_confirm_shot,
        ):
            layout.addWidget(chk)

        info = QLabel(
            "Privacy Guarantee:\n"
            "• All AI reasoning runs locally through Ollama.\n"
            "• Voice playback runs locally/offline via Windows Speech.\n"
            "• SYNA never records your screen continuously.\n"
            "• Files are never permanently deleted or overwritten without explicit confirmation."
        )
        info.setWordWrap(True)
        info.setStyleSheet(
            f"color: {TEXT_SECONDARY}; font-size: 11.5px; "
            "background-color: rgba(168, 85, 247, 0.10); border-radius: 10px; padding: 10px;"
        )
        layout.addSpacing(8)
        layout.addWidget(info)
        layout.addStretch()
        return tab

    # ------------------------------------------------------------------
    # Voice UI helpers
    # ------------------------------------------------------------------
    def _populate_voices(self) -> None:
        engine = self.combo_engine.currentData() or self.config.tts_engine
        voices = self.voice.list_voices(engine)
        self.combo_voice.clear()
        for v in voices:
            self.combo_voice.addItem(v.label, v.name)
        idx = self.combo_voice.findData(self.config.tts_voice_name)
        if idx >= 0:
            self.combo_voice.setCurrentIndex(idx)

    def _update_preset_desc(self) -> None:
        key = self.combo_preset.currentData() or "custom"
        preset = VOICE_PRESETS.get(key)
        self.lbl_preset_desc.setText(preset.description if preset else "")

    def _on_preset_changed(self) -> None:
        key = self.combo_preset.currentData() or "custom"
        preset = VOICE_PRESETS.get(key)
        self._update_preset_desc()
        if preset and preset.key != "custom":
            self._updating_preset = True
            self.slider_rate.setValue(int(round(preset.rate * 100)))
            self.slider_pitch.setValue(int(round(preset.pitch * 100)))
            self.slider_vol.setValue(int(round(preset.volume * 100)))
            self.lbl_rate.setText(f"{self.slider_rate.value():+d}%")
            self.lbl_pitch.setText(f"{self.slider_pitch.value():+d}%")
            self.lbl_vol.setText(f"{self.slider_vol.value()}%")
            self._updating_preset = False

    def _on_slider_tweaked(self, label: QLabel, text: str) -> None:
        label.setText(text)
        if not self._updating_preset:
            idx = self.combo_preset.findData("custom")
            if idx >= 0 and self.combo_preset.currentIndex() != idx:
                self.combo_preset.blockSignals(True)
                self.combo_preset.setCurrentIndex(idx)
                self.combo_preset.blockSignals(False)
                self._update_preset_desc()

    def _test_voice(self) -> None:
        engine = self.combo_engine.currentData() or self.config.tts_engine
        voice_name = self.combo_voice.currentData() or ""
        self.voice.test_voice(
            engine=engine,
            voice_name=voice_name,
            rate=self.slider_rate.value() / 100.0,
            pitch=self.slider_pitch.value() / 100.0,
            volume=self.slider_vol.value() / 100.0,
        )

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def _test_ollama(self) -> None:
        tmp = SynaConfig.from_dict(self.config.to_dict())
        tmp.ollama_url = self.edit_url.text().strip()
        tmp.ollama_model = self.edit_model.text().strip()
        status = OllamaClient(tmp).check_health()
        ok = status.reachable and status.model_available
        self.lbl_conn.setText(status.message)
        self.lbl_conn.setStyleSheet(
            f"color: {STATUS_GREEN if ok else STATUS_RED}; font-size: 11.5px;"
        )

    def _refresh_memory_table(self) -> None:
        items = self.memory.list_all()
        self.mem_table.setRowCount(len(items))
        for row, entry in enumerate(items):
            self.mem_table.setItem(row, 0, QTableWidgetItem(str(entry.get("key", ""))))
            self.mem_table.setItem(row, 1, QTableWidgetItem(str(entry.get("value", ""))))
            self.mem_table.setItem(row, 2, QTableWidgetItem(str(entry.get("category", ""))))

    def _add_memory(self) -> None:
        key = self.edit_mem_key.text().strip()
        val = self.edit_mem_val.text().strip()
        if not key or not val:
            return
        self.memory.remember(key, val, "preference")
        self.edit_mem_key.clear()
        self.edit_mem_val.clear()
        self._refresh_memory_table()

    def _delete_memory(self) -> None:
        row = self.mem_table.currentRow()
        if row < 0:
            return
        key_item = self.mem_table.item(row, 0)
        if key_item:
            self.memory.forget(key_item.text())
            self._refresh_memory_table()

    def _clear_history(self) -> None:
        answer = QMessageBox.question(
            self,
            "Clear Chat History",
            "Clear SYNA's saved conversation history? (Your remembered preferences will stay safe.)",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.memory.clear_conversations()
            self.history_cleared.emit()

    def _open_data_folder(self) -> None:
        if os.name == "nt":
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            os.startfile(str(DATA_DIR))  # type: ignore[attr-defined]

    def _save(self) -> None:
        self.config.ollama_url = self.edit_url.text().strip() or self.config.ollama_url
        self.config.ollama_model = self.edit_model.text().strip() or self.config.ollama_model
        self.config.user_name = self.edit_user_name.text().strip()
        self.config.temperature = float(self.spin_temp.value())
        self.config.max_agent_steps = int(self.spin_steps.value())
        self.config.request_timeout_seconds = int(self.spin_timeout.value())
        self.config.extra_instructions = self.edit_extra.toPlainText().strip()

        self.config.tts_enabled = self.chk_tts.isChecked()
        self.config.tts_engine = str(self.combo_engine.currentData() or "winrt")
        self.config.tts_voice_name = str(self.combo_voice.currentData() or "")
        self.config.tts_personality = str(self.combo_preset.currentData() or "friendly_soft")
        self.config.tts_rate = self.slider_rate.value() / 100.0
        self.config.tts_pitch = self.slider_pitch.value() / 100.0
        self.config.tts_volume = self.slider_vol.value() / 100.0

        self.config.cat_scale = self.slider_scale.value() / 100.0
        self.config.always_on_top = self.chk_top.isChecked()
        self.config.start_with_windows = self.chk_startup.isChecked()
        self.config.idle_wandering = self.chk_wander.isChecked()
        self.config.start_peeking = self.chk_peek.isChecked()
        self.config.auto_sleep_seconds = int(self.spin_sleep.value())

        self.config.confirm_terminal_commands = self.chk_confirm_term.isChecked()
        self.config.confirm_file_changes = self.chk_confirm_files.isChecked()
        self.config.confirm_app_close = self.chk_confirm_close.isChecked()
        self.config.confirm_screenshots = self.chk_confirm_shot.isChecked()

        self.config_saved.emit()
        self.accept()

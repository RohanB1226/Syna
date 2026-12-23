"""High-level VoiceManager coordinating TTS playback, presets, cleanup & STT hooks."""

from __future__ import annotations

import re
import threading
from abc import ABC, abstractmethod
from typing import List, Optional

from PySide6.QtCore import QObject, Signal

from syna.config import SynaConfig
from syna.core.logger import get_logger
from syna.voice.providers import (
    VOICE_PRESETS,
    TextToSpeechProvider,
    VoiceDescriptor,
    available_tts_engines,
    create_tts_provider,
)

log = get_logger("voice")


class SpeechToTextProvider(ABC):
    """Future pluggable interface for microphone capture + speech-to-text."""

    @abstractmethod
    def is_available(self) -> bool:
        raise NotImplementedError

    @abstractmethod
    def transcribe_once(self, timeout_seconds: int = 8) -> str:
        raise NotImplementedError


def clean_text_for_speech(text: str) -> str:
    """Strip markdown, code blocks, URLs, and decorative symbols for natural speech."""
    cleaned = re.sub(r"```.*?```", " I've put the code snippet in the chat. ", text, flags=re.DOTALL)
    cleaned = re.sub(r"\[([^\]]+)\]\(https?://[^\s)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"https?://\S+", " link ", cleaned)
    cleaned = re.sub(r"[*_`#>~|]", "", cleaned)
    # Remove common decorative emojis that sound awkward when read aloud
    cleaned = re.sub(
        r"[\U0001F300-\U0001FAFF\u2600-\u27BF]+",
        "",
        cleaned,
    )
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:900]


class VoiceManager(QObject):
    """Coordinates voice customization, interruptible TTS playback & STT hooks."""

    speaking_changed = Signal(bool)
    listening_changed = Signal(bool)
    transcript_ready = Signal(str)
    voice_notice = Signal(str)

    def __init__(
        self,
        config: Optional[SynaConfig] = None,
        tts: Optional[TextToSpeechProvider] = None,
        stt: Optional[SpeechToTextProvider] = None,
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self.config = config or SynaConfig()
        self.stt = stt
        self._tts: Optional[TextToSpeechProvider] = None
        self.set_provider(tts or create_tts_provider(self.config.tts_engine, parent=self))
        self.apply_config(self.config)

    @property
    def enabled(self) -> bool:
        return bool(self.config.tts_enabled)

    @enabled.setter
    def enabled(self, value: bool) -> None:
        self.config.tts_enabled = bool(value)
        if not value:
            self.stop_speaking()

    @property
    def tts(self) -> TextToSpeechProvider:
        assert self._tts is not None
        return self._tts

    def set_provider(self, provider: TextToSpeechProvider) -> None:
        if self._tts is not None:
            try:
                self._tts.state_changed.disconnect(self.speaking_changed.emit)
                self._tts.error_occurred.disconnect(self.voice_notice.emit)
                self._tts.stop()
            except Exception:
                pass
        self._tts = provider
        self._tts.state_changed.connect(self.speaking_changed.emit)
        self._tts.error_occurred.connect(self.voice_notice.emit)

    def available_engines(self) -> List[str]:
        return available_tts_engines()

    def list_voices(self, engine: Optional[str] = None) -> List[VoiceDescriptor]:
        target_engine = engine or self.config.tts_engine
        if self._tts is not None and self._tts.provider_id == target_engine:
            return self._tts.list_voices()
        temp = create_tts_provider(target_engine, parent=self)
        voices = temp.list_voices()
        temp.deleteLater()
        return voices

    def apply_config(self, config: SynaConfig) -> None:
        self.config = config
        if self._tts is None or self._tts.provider_id != config.tts_engine:
            self.set_provider(create_tts_provider(config.tts_engine, parent=self))

        rate, pitch, volume = config.tts_rate, config.tts_pitch, config.tts_volume
        preset = VOICE_PRESETS.get(config.tts_personality)
        if preset and preset.key != "custom":
            rate, pitch, volume = preset.rate, preset.pitch, preset.volume

        self.tts.apply_settings(
            voice_name=config.tts_voice_name,
            rate=rate,
            pitch=pitch,
            volume=volume,
        )

    def speak(self, text: str, *, force: bool = False) -> None:
        """Speak text aloud immediately (interrupts any prior utterance)."""
        if not force and not self.config.tts_enabled:
            return
        cleaned = clean_text_for_speech(text)
        if not cleaned:
            return
        self.tts.speak(cleaned)

    def speak_async(self, text: str) -> None:
        """Alias kept for clean call sites; QTextToSpeech is already non-blocking."""
        self.speak(text)

    def test_voice(
        self,
        *,
        engine: str,
        voice_name: str,
        rate: float,
        pitch: float,
        volume: float,
        sample_text: str = "Hi! I'm SYNA, your purple desktop companion. How does my voice sound?",
    ) -> None:
        """Preview unsaved voice settings immediately."""
        if self._tts is None or self._tts.provider_id != engine:
            self.set_provider(create_tts_provider(engine, parent=self))
        self.tts.apply_settings(voice_name=voice_name, rate=rate, pitch=pitch, volume=volume)
        self.tts.speak(sample_text)

    def stop_speaking(self) -> None:
        if self._tts is not None:
            self._tts.stop()

    def toggle_listening(self) -> None:
        if self.stt is None or not self.stt.is_available():
            self.voice_notice.emit(
                "Voice input plugin isn't installed yet — SYNA's VoiceManager is ready "
                "for Whisper or SpeechRecognition when you add it!"
            )
            return

        def _listen() -> None:
            self.listening_changed.emit(True)
            try:
                text = self.stt.transcribe_once()
                if text.strip():
                    self.transcript_ready.emit(text.strip())
            except Exception as exc:
                self.voice_notice.emit(f"Voice capture error: {exc}")
            finally:
                self.listening_changed.emit(False)

        threading.Thread(target=_listen, daemon=True).start()

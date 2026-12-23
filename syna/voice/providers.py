"""Modular Text-to-Speech provider interfaces and implementations.

Default local/offline provider uses PySide6.QtTextToSpeech (Windows WinRT
OneCore & SAPI engines) for zero-latency, truly interruptible playback with
real voice selection, rate, pitch, and volume control.
"""

from __future__ import annotations

import importlib.util
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Dict, List, Optional

from PySide6.QtCore import QObject, Signal
from PySide6.QtTextToSpeech import QTextToSpeech, QVoice

from syna.core.logger import get_logger

log = get_logger("voice.providers")


@dataclass
class VoiceDescriptor:
    """Metadata describing one selectable voice."""

    id: str
    name: str
    engine: str
    gender: str = ""
    locale: str = ""

    @property
    def label(self) -> str:
        parts = [self.name]
        meta = " · ".join(p for p in (self.gender, self.locale) if p)
        if meta:
            parts.append(f"({meta})")
        return " ".join(parts)


@dataclass
class VoicePreset:
    """Friendly voice personality tuning preset."""

    key: str
    label: str
    description: str
    rate: float
    pitch: float
    volume: float


VOICE_PRESETS: Dict[str, VoicePreset] = {
    "friendly_soft": VoicePreset(
        key="friendly_soft",
        label="Friendly & Soft",
        description="Warm, gentle, approachable default companion voice.",
        rate=0.04,
        pitch=0.14,
        volume=0.90,
    ),
    "playful": VoicePreset(
        key="playful",
        label="Playful & Bright",
        description="Upbeat, lively tone with a tiny extra bounce.",
        rate=0.12,
        pitch=0.26,
        volume=0.95,
    ),
    "calm": VoicePreset(
        key="calm",
        label="Calm & Cozy",
        description="Unrushed, soothing voice ideal for late-night work.",
        rate=-0.08,
        pitch=-0.02,
        volume=0.80,
    ),
    "crisp": VoicePreset(
        key="crisp",
        label="Crisp Assistant",
        description="Clear, neutral, slightly faster delivery for productivity.",
        rate=0.15,
        pitch=0.0,
        volume=0.95,
    ),
    "custom": VoicePreset(
        key="custom",
        label="Custom",
        description="Use your exact speed, pitch, and volume sliders.",
        rate=0.0,
        pitch=0.0,
        volume=0.90,
    ),
}


class TextToSpeechProvider(QObject):
    """Abstract base for pluggable local or online TTS backends."""

    state_changed = Signal(bool)  # True when speaking, False when finished/stopped
    error_occurred = Signal(str)

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)

    @property
    @abstractmethod
    def provider_id(self) -> str:
        raise NotImplementedError

    @abstractmethod
    def list_voices(self) -> List[VoiceDescriptor]:
        raise NotImplementedError

    @abstractmethod
    def apply_settings(
        self,
        *,
        voice_name: str,
        rate: float,
        pitch: float,
        volume: float,
    ) -> None:
        raise NotImplementedError

    @abstractmethod
    def speak(self, text: str) -> None:
        raise NotImplementedError

    @abstractmethod
    def stop(self) -> None:
        raise NotImplementedError


class QtNativeTTSProvider(TextToSpeechProvider):
    """Local/offline TTS backed by PySide6.QtTextToSpeech (WinRT or SAPI)."""

    def __init__(self, engine: str = "winrt", parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        available = [e for e in QTextToSpeech.availableEngines() if e != "mock"]
        if engine in available:
            chosen = engine
        elif "winrt" in available:
            chosen = "winrt"
        elif "sapi" in available:
            chosen = "sapi"
        elif available:
            chosen = available[0]
        else:
            chosen = "mock"

        self._engine_name = chosen
        self._tts = QTextToSpeech(chosen, self)
        self._tts.stateChanged.connect(self._on_qt_state_changed)
        self._voices_cache: List[QVoice] = list(self._tts.availableVoices())
        self._is_speaking = False
        log.info(
            "QtNativeTTSProvider initialized (engine=%s, voices=%d)",
            chosen,
            len(self._voices_cache),
        )

    @property
    def provider_id(self) -> str:
        return self._engine_name

    def _on_qt_state_changed(self, state: QTextToSpeech.State) -> None:
        speaking = state == QTextToSpeech.State.Speaking
        if speaking != self._is_speaking:
            self._is_speaking = speaking
            self.state_changed.emit(speaking)
        if state == QTextToSpeech.State.Error:
            msg = self._tts.errorString() or "Speech playback error."
            log.warning("TTS error (%s): %s", self._engine_name, msg)
            self.error_occurred.emit(msg)

    def list_voices(self) -> List[VoiceDescriptor]:
        self._voices_cache = list(self._tts.availableVoices())
        out: List[VoiceDescriptor] = []
        for voice in self._voices_cache:
            gender = voice.gender().name if voice.gender() else ""
            locale = voice.locale().name().replace("_", "-") if voice.locale() else ""
            out.append(
                VoiceDescriptor(
                    id=voice.name(),
                    name=voice.name(),
                    engine=self._engine_name,
                    gender=gender,
                    locale=locale,
                )
            )
        return out

    def apply_settings(
        self,
        *,
        voice_name: str,
        rate: float,
        pitch: float,
        volume: float,
    ) -> None:
        clamped_rate = max(-1.0, min(1.0, float(rate)))
        clamped_pitch = max(-1.0, min(1.0, float(pitch)))
        clamped_vol = max(0.0, min(1.0, float(volume)))

        self._tts.setRate(clamped_rate)
        self._tts.setPitch(clamped_pitch)
        self._tts.setVolume(clamped_vol)

        if voice_name:
            target_low = voice_name.strip().lower()
            selected = None
            for v in self._voices_cache:
                if v.name().lower() == target_low:
                    selected = v
                    break
            if selected is None:
                for v in self._voices_cache:
                    if target_low in v.name().lower():
                        selected = v
                        break
            if selected is not None:
                self._tts.setVoice(selected)

    def speak(self, text: str) -> None:
        self._tts.stop(QTextToSpeech.BoundaryHint.Immediate)
        self._tts.say(text)

    def stop(self) -> None:
        self._tts.stop(QTextToSpeech.BoundaryHint.Immediate)
        if self._is_speaking:
            self._is_speaking = False
            self.state_changed.emit(False)


def available_tts_engines() -> List[str]:
    """Return usable TTS engine IDs detected on this system."""
    engines = [e for e in QTextToSpeech.availableEngines() if e != "mock"]
    # Keep preferred local OneCore engine first
    engines.sort(key=lambda name: {"winrt": 0, "sapi": 1}.get(name, 2))
    if importlib.util.find_spec("edge_tts"):
        engines.append("edge_tts")
    return engines or ["mock"]


def create_tts_provider(engine: str, parent: Optional[QObject] = None) -> TextToSpeechProvider:
    """Factory creating the requested modular TTS provider with safe fallback."""
    return QtNativeTTSProvider(engine=engine, parent=parent)

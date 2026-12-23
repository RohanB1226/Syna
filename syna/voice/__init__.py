"""Modular voice package for SYNA (offline QTextToSpeech + extensible providers)."""

from syna.voice.engine import SpeechToTextProvider, VoiceManager, clean_text_for_speech
from syna.voice.providers import (
    VOICE_PRESETS,
    QtNativeTTSProvider,
    TextToSpeechProvider,
    VoiceDescriptor,
    VoicePreset,
    available_tts_engines,
    create_tts_provider,
)

__all__ = [
    "QtNativeTTSProvider",
    "SpeechToTextProvider",
    "TextToSpeechProvider",
    "VOICE_PRESETS",
    "VoiceDescriptor",
    "VoiceManager",
    "VoicePreset",
    "available_tts_engines",
    "clean_text_for_speech",
    "create_tts_provider",
]

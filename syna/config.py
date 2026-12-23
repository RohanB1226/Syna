"""Configuration model and JSON persistence for SYNA."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict

from syna.core.paths import CONFIG_PATH, ensure_data_dirs


@dataclass
class SynaConfig:
    """User-configurable settings stored in data/config.json."""

    ollama_url: str = "http://localhost:11434/api/chat"
    ollama_model: str = "llama3.2:3b"
    request_timeout_seconds: int = 120
    max_agent_steps: int = 6
    max_history_messages: int = 24
    temperature: float = 0.4

    # Character & desktop behaviour
    cat_scale: float = 1.0
    idle_wandering: bool = True
    auto_sleep_seconds: int = 180
    always_on_top: bool = True
    start_peeking: bool = False
    start_with_windows: bool = True
    cat_pos_x: int | None = None
    cat_pos_y: int | None = None

    # Voice (modular TTS system)
    tts_enabled: bool = True
    tts_engine: str = "winrt"
    tts_voice_name: str = "Microsoft Zira"
    tts_personality: str = "friendly_soft"
    tts_rate: float = 0.04     # -1.0 (slow) to +1.0 (fast)
    tts_pitch: float = 0.14    # -1.0 (low) to +1.0 (high)
    tts_volume: float = 0.90   # 0.0 (mute) to 1.0 (max)

    # Safety & privacy
    confirm_terminal_commands: bool = True
    confirm_file_changes: bool = True
    confirm_app_close: bool = True
    confirm_screenshots: bool = True

    # Assistant profile
    user_name: str = ""
    extra_instructions: str = ""
    quick_actions: list[str] = field(
        default_factory=lambda: [
            "Organise my Downloads",
            "Recent downloads",
            "What apps are open?",
            "Open YouTube in Chrome",
        ]
    )

    @property
    def ollama_base_url(self) -> str:
        """Return base Ollama server URL (e.g., http://localhost:11434)."""
        url = self.ollama_url.rstrip("/")
        if url.endswith("/api/chat"):
            return url[: -len("/api/chat")]
        return url

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SynaConfig":
        valid_fields = set(cls.__dataclass_fields__.keys())
        filtered = {k: v for k, v in data.items() if k in valid_fields}
        # Migrate legacy integer tts_rate values cleanly into [-1.0, 1.0]
        if "tts_rate" in filtered:
            try:
                raw_rate = filtered["tts_rate"]
                if isinstance(raw_rate, int) and "tts_personality" not in data:
                    filtered["tts_rate"] = 0.04
                else:
                    rate = float(raw_rate)
                    if abs(rate) > 1.0:
                        rate = max(-1.0, min(1.0, rate * 0.1))
                    filtered["tts_rate"] = rate
            except (TypeError, ValueError):
                filtered["tts_rate"] = 0.04
        return cls(**filtered)


def atomic_write_json(path: Path, payload: Any) -> None:
    """Safely write JSON via temp file + atomic replace."""
    ensure_data_dirs()
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def load_config(path: Path = CONFIG_PATH) -> SynaConfig:
    """Load configuration from disk, creating defaults if missing or corrupt."""
    ensure_data_dirs()
    if not path.exists():
        cfg = SynaConfig()
        save_config(cfg, path)
        return cfg
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("Config root must be an object")
        return SynaConfig.from_dict(data)
    except Exception:
        cfg = SynaConfig()
        save_config(cfg, path)
        return cfg


def save_config(cfg: SynaConfig, path: Path = CONFIG_PATH) -> None:
    """Persist configuration safely."""
    atomic_write_json(path, cfg.to_dict())

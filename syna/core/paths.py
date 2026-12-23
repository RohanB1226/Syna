"""Filesystem and Windows user directory helpers."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Dict

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = PROJECT_ROOT / "data"
SCREENSHOTS_DIR = DATA_DIR / "screenshots"
LOGS_DIR = DATA_DIR / "logs"

CONFIG_PATH = DATA_DIR / "config.json"
MEMORY_PATH = DATA_DIR / "memory.json"
CONVERSATIONS_PATH = DATA_DIR / "conversations.json"


def ensure_data_dirs() -> None:
    """Ensure all runtime data directories exist."""
    for folder in (DATA_DIR, SCREENSHOTS_DIR, LOGS_DIR):
        folder.mkdir(parents=True, exist_ok=True)


def _win_shell_folder(name: str, fallback: Path) -> Path:
    """Look up a Windows shell folder from the registry, with safe fallback."""
    if os.name == "nt":
        try:
            import winreg

            subkey = (
                r"Software\Microsoft\Windows\CurrentVersion\Explorer"
                r"\User Shell Folders"
            )
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, subkey) as key:
                raw_value, _ = winreg.QueryValueEx(key, name)
                expanded = os.path.expandvars(str(raw_value))
                candidate = Path(expanded)
                if candidate.exists():
                    return candidate
        except OSError:
            pass
    return fallback


def get_user_folders() -> Dict[str, Path]:
    """Return common Windows user directories."""
    home = Path.home()
    return {
        "home": home,
        "desktop": _win_shell_folder("Desktop", home / "Desktop"),
        "documents": _win_shell_folder("Personal", home / "Documents"),
        "downloads": _win_shell_folder(
            "{374DE290-123F-4565-9164-39C4925E467B}", home / "Downloads"
        ),
        "pictures": _win_shell_folder("My Pictures", home / "Pictures"),
        "music": _win_shell_folder("My Music", home / "Music"),
        "videos": _win_shell_folder("My Video", home / "Videos"),
    }


def resolve_user_path(raw_path: str | Path) -> Path:
    """Expand friendly folder names, env vars, and '~' into an absolute Path."""
    text = str(raw_path).strip().strip('"').strip("'")
    if not text:
        return Path.home()

    lowered = text.lower().replace("\\", "/")
    folders = get_user_folders()

    for key, folder in folders.items():
        if lowered == key:
            return folder
        prefix = f"{key}/"
        if lowered.startswith(prefix):
            return folder / text[len(prefix):]

    expanded = os.path.expandvars(os.path.expanduser(text))
    return Path(expanded).resolve()

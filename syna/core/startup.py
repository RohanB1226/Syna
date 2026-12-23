"""Windows login auto-startup integration (HKCU Run key, venv & EXE aware)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from syna.core.logger import get_logger
from syna.core.paths import PROJECT_ROOT

log = get_logger("core.startup")

RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE_NAME = "SYNA_Desktop_Assistant"


def build_startup_command() -> str:
    """Return the exact command Windows should run on user login.

    - Packaged EXE (PyInstaller `sys.frozen`): launches the EXE directly.
    - Development/venv setup: launches `venv\\Scripts\\pythonw.exe` with `main.py`
      (no console window, no VS Code needed, no manual venv activation).
    """
    if getattr(sys, "frozen", False):
        return f'"{Path(sys.executable).resolve()}"'

    main_script = (PROJECT_ROOT / "main.py").resolve()
    venv_pythonw = PROJECT_ROOT / "venv" / "Scripts" / "pythonw.exe"
    venv_python = PROJECT_ROOT / "venv" / "Scripts" / "python.exe"
    if venv_pythonw.exists():
        exe = venv_pythonw.resolve()
    elif venv_python.exists():
        exe = venv_python.resolve()
    else:
        exe = Path(sys.executable).resolve()
        candidate_w = exe.with_name("pythonw.exe")
        if candidate_w.exists():
            exe = candidate_w

    return f'"{exe}" "{main_script}"'


def is_startup_enabled() -> bool:
    """Return True if SYNA is currently registered in Windows login startup."""
    if os.name != "nt":
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, RUN_VALUE_NAME)
            return bool(str(val).strip())
    except FileNotFoundError:
        return False
    except OSError as exc:
        log.debug("Failed reading startup registry key: %s", exc)
        return False


def set_startup_enabled(enabled: bool) -> tuple[bool, str]:
    """Enable or disable automatic Windows login startup for SYNA."""
    if os.name != "nt":
        return False, "Windows startup integration is only available on Windows."
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_SET_VALUE
        ) as key:
            if enabled:
                cmd = build_startup_command()
                winreg.SetValueEx(key, RUN_VALUE_NAME, 0, winreg.REG_SZ, cmd)
                log.info("Enabled Start with Windows: %s", cmd)
                return True, f"SYNA will start automatically when you sign into Windows."
            try:
                winreg.DeleteValue(key, RUN_VALUE_NAME)
            except FileNotFoundError:
                pass
            log.info("Disabled Start with Windows.")
            return True, "Automatic Windows startup disabled."
    except OSError as exc:
        log.warning("Failed updating Windows startup key: %s", exc)
        return False, f"Couldn't update Windows startup setting: {exc}"

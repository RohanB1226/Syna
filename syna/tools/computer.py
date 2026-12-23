"""Windows computer-control tools (apps, windows, websites, terminal)."""

from __future__ import annotations

import ctypes
import os
import re
import shutil
import subprocess
import webbrowser
from ctypes import wintypes
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from syna.config import SynaConfig
from syna.core.logger import get_logger
from syna.tools.base import ConfirmationPreview, ToolRegistry, ToolResult, ToolSpec

log = get_logger("tools.computer")

# Friendly app aliases -> possible executables or shell targets
_APP_ALIASES: Dict[str, List[str]] = {
    "chrome": ["chrome.exe", r"Google\Chrome\Application\chrome.exe"],
    "google chrome": ["chrome.exe", r"Google\Chrome\Application\chrome.exe"],
    "edge": ["msedge.exe", r"Microsoft\Edge\Application\msedge.exe"],
    "microsoft edge": ["msedge.exe", r"Microsoft\Edge\Application\msedge.exe"],
    "firefox": ["firefox.exe", r"Mozilla Firefox\firefox.exe"],
    "brave": ["brave.exe", r"BraveSoftware\Brave-Browser\Application\brave.exe"],
    "notepad": ["notepad.exe"],
    "calculator": ["calc.exe"],
    "calc": ["calc.exe"],
    "explorer": ["explorer.exe"],
    "file explorer": ["explorer.exe"],
    "files": ["explorer.exe"],
    "cmd": ["cmd.exe"],
    "command prompt": ["cmd.exe"],
    "powershell": ["powershell.exe"],
    "terminal": ["wt.exe", "powershell.exe"],
    "windows terminal": ["wt.exe", "powershell.exe"],
    "vscode": ["code.cmd", "code.exe", r"Microsoft VS Code\Code.exe"],
    "vs code": ["code.cmd", "code.exe", r"Microsoft VS Code\Code.exe"],
    "visual studio code": ["code.cmd", "code.exe", r"Microsoft VS Code\Code.exe"],
    "paint": ["mspaint.exe"],
    "task manager": ["taskmgr.exe"],
    "settings": ["ms-settings:"],
    "word": ["winword.exe"],
    "excel": ["excel.exe"],
    "powerpoint": ["powerpnt.exe"],
    "spotify": ["spotify.exe"],
    "discord": ["discord.exe"],
    "snipping tool": ["snippingtool.exe"],
}

# Patterns that should never run automatically even if requested
_BLOCKED_CMD_PATTERNS = [
    r"\bformat\s+[a-z]:",
    r"\bdiskpart\b",
    r"\bbcdedit\b",
    r"\breg\s+delete\s+hklm",
    r"\bremove-item\s+.*-recurse\s+.*c:\\\s*$",
    r"\brm\s+-rf\s+/(?:\s|$)",
    r"\bdel\s+/[fsq].*c:\\windows",
    r"\bshutdown\s+/[rs]",
]


def _normalize_url(raw_url: str) -> str:
    url = raw_url.strip()
    if not url:
        return ""
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", url):
        if "." not in url:
            # Friendly shortcut (e.g., "youtube" -> https://www.youtube.com)
            url = f"https://www.{url}.com"
        else:
            url = f"https://{url}"
    return url


def _find_executable(app_name: str) -> Optional[str]:
    key = app_name.strip().lower()
    candidates = list(_APP_ALIASES.get(key, [app_name.strip(), f"{app_name.strip()}.exe"]))

    program_dirs = [
        os.environ.get("ProgramFiles", r"C:\Program Files"),
        os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
        os.environ.get("LOCALAPPDATA", ""),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs"),
    ]

    for candidate in candidates:
        if candidate.endswith(":"):
            return candidate
        which_hit = shutil.which(candidate)
        if which_hit:
            return which_hit
        if os.path.isabs(candidate) and os.path.exists(candidate):
            return candidate
        for base in program_dirs:
            if not base:
                continue
            full = os.path.join(base, candidate)
            if os.path.exists(full):
                return full

    # Search Start Menu shortcuts for a fuzzy match
    if os.name == "nt":
        shortcut_roots = [
            Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
            Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
        ]
        for root in shortcut_roots:
            if not root.exists():
                continue
            for lnk in root.rglob("*.lnk"):
                if key in lnk.stem.lower():
                    return str(lnk)
    return None


def enum_visible_windows() -> List[Dict[str, Any]]:
    """Return visible top-level desktop windows on Windows using Win32 ctypes."""
    if os.name != "nt":
        return []

    user32 = ctypes.windll.user32
    windows: List[Dict[str, Any]] = []

    EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def _get_process_name(pid: int) -> str:
        try:
            kernel32 = ctypes.windll.kernel32
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if not handle:
                return ""
            try:
                buf = ctypes.create_unicode_buffer(260)
                size = wintypes.DWORD(260)
                if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                    return os.path.basename(buf.value)
            finally:
                kernel32.CloseHandle(handle)
        except Exception:
            pass
        return ""

    def callback(hwnd: int, _lparam: int) -> bool:
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value.strip()
        if not title or title in ("Program Manager", "Default IME", "MSCTFIME UI"):
            return True

        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        windows.append(
            {
                "hwnd": int(hwnd),
                "pid": int(pid.value),
                "process": _get_process_name(int(pid.value)),
                "title": title,
            }
        )
        return True

    user32.EnumWindows(EnumWindowsProc(callback), 0)
    return windows


def _focus_window(hwnd: int) -> bool:
    if os.name != "nt":
        return False
    user32 = ctypes.windll.user32
    SW_RESTORE = 9
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    return bool(user32.SetForegroundWindow(hwnd))


def open_website_impl(url: str, browser: str = "") -> Tuple[bool, str]:
    normalized = _normalize_url(url)
    if not normalized:
        return False, "No URL provided."
    if not normalized.lower().startswith(("http://", "https://")):
        return False, f"Refused unsupported URL scheme: {normalized}"

    browser_clean = (browser or "").strip()
    if browser_clean:
        exe = _find_executable(browser_clean)
        if exe and not exe.endswith(":"):
            subprocess.Popen([exe, normalized], close_fds=True)
            return True, f"Opened {normalized} in {browser_clean}."
    opened = webbrowser.open(normalized, new=2)
    if opened:
        return True, f"Opened {normalized} in your default browser."
    if os.name == "nt":
        os.startfile(normalized)  # type: ignore[attr-defined]
        return True, f"Opened {normalized}."
    return False, f"Could not open {normalized}."


def register_computer_tools(registry: ToolRegistry, config: SynaConfig) -> None:
    """Register Windows computer control tools."""

    def handle_open_app(args: Dict[str, Any]) -> ToolResult:
        name = str(args.get("app_name", "")).strip()
        target_args = str(args.get("arguments", "")).strip()
        if not name:
            return ToolResult(False, "Please tell me which application to open.")

        target = _find_executable(name)
        if target is None:
            # Try Windows `start` fallback for registered App Paths / protocols
            if os.name == "nt":
                try:
                    os.startfile(name)  # type: ignore[attr-defined]
                    return ToolResult(True, f"Launched '{name}'.", {"app": name})
                except OSError:
                    pass
            return ToolResult(
                False,
                f"I couldn't find an application matching '{name}'.",
                error="Application not found",
            )

        try:
            if target.endswith(":") or target.lower().endswith(".lnk"):
                os.startfile(target)  # type: ignore[attr-defined]
            elif target_args:
                cmd = [target, target_args]
                subprocess.Popen(cmd, close_fds=True)
            else:
                subprocess.Popen([target], close_fds=True)
            return ToolResult(
                True,
                f"Opened {name}.",
                {"app": name, "path": target, "arguments": target_args},
            )
        except Exception as exc:
            return ToolResult(False, f"Failed to launch '{name}': {exc}", error=str(exc))

    def handle_list_apps(_args: Dict[str, Any]) -> ToolResult:
        wins = enum_visible_windows()
        slim = [
            {"title": w["title"], "process": w["process"], "pid": w["pid"]}
            for w in wins[:30]
        ]
        return ToolResult(
            True,
            f"Found {len(wins)} open application windows.",
            {"windows": slim},
        )

    def handle_switch_app(args: Dict[str, Any]) -> ToolResult:
        query = str(args.get("app_name", "")).strip().lower()
        if not query:
            return ToolResult(False, "Please specify which app or window to switch to.")
        wins = enum_visible_windows()
        for win in wins:
            if query in win["title"].lower() or query in win["process"].lower():
                ok = _focus_window(win["hwnd"])
                return ToolResult(
                    ok,
                    f"Switched to '{win['title']}'." if ok else f"Found '{win['title']}' but Windows prevented focusing it.",
                    {"title": win["title"], "process": win["process"]},
                )
        return ToolResult(False, f"No open window matched '{args.get('app_name')}'.")

    def confirm_close_app(args: Dict[str, Any]) -> Optional[ConfirmationPreview]:
        if not config.confirm_app_close:
            return None
        name = str(args.get("app_name", "")).strip()
        if not name:
            return None
        key = name.lower()
        matches = [
            f"{w['title']} ({w['process'] or w['pid']})"
            for w in enum_visible_windows()
            if key in w["title"].lower() or key in w["process"].lower()
        ]
        return ConfirmationPreview(
            title=f"Close '{name}'?",
            details="Any unsaved work in this application could be lost.",
            items=matches[:8] if matches else [f"Process matching: {name}"],
        )

    def handle_close_app(args: Dict[str, Any]) -> ToolResult:
        name = str(args.get("app_name", "")).strip()
        if not name:
            return ToolResult(False, "No application name specified.")
        exe = name if name.lower().endswith(".exe") else f"{name}.exe"
        key = name.lower()

        # Prefer exact process names found in visible windows
        pids = {
            w["pid"]
            for w in enum_visible_windows()
            if key in w["title"].lower() or key in w["process"].lower()
        }
        closed: List[str] = []
        if pids:
            for pid in sorted(pids):
                proc = subprocess.run(
                    ["taskkill", "/PID", str(pid), "/T"],
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                if proc.returncode == 0:
                    closed.append(f"PID {pid}")
        else:
            proc = subprocess.run(
                ["taskkill", "/IM", exe],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if proc.returncode == 0:
                closed.append(exe)
            else:
                return ToolResult(
                    False,
                    f"Couldn't close '{name}'. It may not be running.",
                    error=(proc.stderr or proc.stdout).strip(),
                )
        if closed:
            return ToolResult(True, f"Sent close request to '{name}'.", {"closed": closed})
        return ToolResult(False, f"No matching processes for '{name}' were closed.")

    def handle_open_website(args: Dict[str, Any]) -> ToolResult:
        url = str(args.get("url", "")).strip()
        browser = str(args.get("browser", "")).strip()
        ok, msg = open_website_impl(url, browser)
        return ToolResult(ok, msg, {"url": _normalize_url(url), "browser": browser or "default"})

    def confirm_terminal(args: Dict[str, Any]) -> Optional[ConfirmationPreview]:
        command = str(args.get("command", "")).strip()
        if not command:
            return None
        for pattern in _BLOCKED_CMD_PATTERNS:
            if re.search(pattern, command, re.IGNORECASE):
                return ConfirmationPreview(
                    title="Blocked dangerous command",
                    details="This command looks destructive and requires careful review.",
                    items=[command],
                )
        if not config.confirm_terminal_commands:
            return None
        shell = str(args.get("shell", "powershell")).strip() or "powershell"
        return ConfirmationPreview(
            title=f"Run {shell} command?",
            details="Please review this command before SYNA executes it.",
            items=[command],
        )

    def handle_terminal(args: Dict[str, Any]) -> ToolResult:
        command = str(args.get("command", "")).strip()
        shell = str(args.get("shell", "powershell")).strip().lower() or "powershell"
        if not command:
            return ToolResult(False, "No command provided.")
        for pattern in _BLOCKED_CMD_PATTERNS:
            if re.search(pattern, command, re.IGNORECASE):
                return ToolResult(
                    False,
                    "Command blocked for safety because it appears destructive.",
                    error="Blocked command pattern",
                )

        if shell == "cmd":
            cmd = ["cmd.exe", "/c", command]
        else:
            cmd = ["powershell.exe", "-NoProfile", "-Command", command]

        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30,
                encoding="utf-8",
                errors="replace",
            )
            stdout = proc.stdout.strip()
            stderr = proc.stderr.strip()
            ok = proc.returncode == 0
            summary = (
                f"Command finished (exit code {proc.returncode})."
                if ok
                else f"Command failed (exit code {proc.returncode})."
            )
            return ToolResult(
                ok,
                summary,
                {
                    "returncode": proc.returncode,
                    "stdout": stdout[:2500],
                    "stderr": stderr[:1200],
                },
                error=stderr[:500] if not ok else "",
            )
        except subprocess.TimeoutExpired:
            return ToolResult(False, "Command timed out after 30 seconds.", error="Timeout")

    registry.register(
        ToolSpec(
            name="open_application",
            description="Launch a Windows application by friendly name (e.g. Chrome, Notepad, Calculator, VS Code, Explorer, Spotify). Optionally pass arguments such as a URL or file path.",
            parameters={
                "type": "object",
                "properties": {
                    "app_name": {
                        "type": "string",
                        "description": "Name of the application to open.",
                    },
                    "arguments": {
                        "type": "string",
                        "description": "Optional command-line argument (e.g., URL for a browser).",
                    },
                },
                "required": ["app_name"],
            },
            handler=handle_open_app,
            category="computer",
            risk_level="safe",
        )
    )

    registry.register(
        ToolSpec(
            name="close_application",
            description="Close a running Windows application by name. Always asks user confirmation first.",
            parameters={
                "type": "object",
                "properties": {
                    "app_name": {
                        "type": "string",
                        "description": "Name of the application or process to close.",
                    }
                },
                "required": ["app_name"],
            },
            handler=handle_close_app,
            category="computer",
            risk_level="confirm",
            confirm_builder=confirm_close_app,
        )
    )

    registry.register(
        ToolSpec(
            name="list_running_apps",
            description="List currently open visible Windows desktop applications and window titles.",
            parameters={"type": "object", "properties": {}},
            handler=handle_list_apps,
            category="computer",
            risk_level="safe",
        )
    )

    registry.register(
        ToolSpec(
            name="switch_to_application",
            description="Bring an already-open application window to the front by title or process name.",
            parameters={
                "type": "object",
                "properties": {
                    "app_name": {
                        "type": "string",
                        "description": "Part of the window title or application name.",
                    }
                },
                "required": ["app_name"],
            },
            handler=handle_switch_app,
            category="computer",
            risk_level="safe",
        )
    )

    registry.register(
        ToolSpec(
            name="open_website",
            description="Open a website URL in the user's default browser or a specific browser (e.g. chrome, edge, firefox). Use this when asked to open a site like YouTube or GitHub.",
            parameters={
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "Website URL or name (e.g., https://youtube.com or youtube).",
                    },
                    "browser": {
                        "type": "string",
                        "description": "Optional browser name such as 'chrome', 'edge', or 'firefox'.",
                    },
                },
                "required": ["url"],
            },
            handler=handle_open_website,
            category="computer",
            risk_level="safe",
        )
    )

    registry.register(
        ToolSpec(
            name="run_terminal_command",
            description="Execute a PowerShell or CMD terminal command on Windows when needed. Asks user confirmation before running.",
            parameters={
                "type": "object",
                "properties": {
                    "command": {
                        "type": "string",
                        "description": "The command string to run.",
                    },
                    "shell": {
                        "type": "string",
                        "enum": ["powershell", "cmd"],
                        "description": "Shell to use (defaults to powershell).",
                    },
                },
                "required": ["command"],
            },
            handler=handle_terminal,
            category="computer",
            risk_level="confirm",
            confirm_builder=confirm_terminal,
        )
    )

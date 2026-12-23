"""Instant deterministic fast-path router for unambiguous everyday commands.

Handles crystal-clear direct requests (e.g., "open downloads", "open chrome",
"open chrome and go to youtube", "recent downloads", "what apps are open?")
in milliseconds without waiting for a local LLM round-trip, while forwarding
complex or multi-step prompts directly to Ollama.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from syna.tools.base import ToolRegistry

_FOLDER_ALIASES: Dict[str, str] = {
    "downloads": "downloads",
    "download": "downloads",
    "downloads folder": "downloads",
    "my downloads": "downloads",
    "my downloads folder": "downloads",
    "desktop": "desktop",
    "my desktop": "desktop",
    "documents": "documents",
    "document": "documents",
    "docs": "documents",
    "documents folder": "documents",
    "my documents": "documents",
    "pictures": "pictures",
    "photos": "pictures",
    "my pictures": "pictures",
    "videos": "videos",
    "my videos": "videos",
    "music": "music",
    "my music": "music",
    "home": "home",
    "home folder": "home",
    "user folder": "home",
}

_KNOWN_SITES: Dict[str, str] = {
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "github": "https://github.com",
    "gmail": "https://mail.google.com",
    "reddit": "https://www.reddit.com",
    "twitter": "https://x.com",
    "x": "https://x.com",
    "instagram": "https://www.instagram.com",
    "chatgpt": "https://chatgpt.com",
    "netflix": "https://www.netflix.com",
    "spotify web": "https://open.spotify.com",
    "whatsapp": "https://web.whatsapp.com",
    "linkedin": "https://www.linkedin.com",
    "wikipedia": "https://www.wikipedia.org",
    "stackoverflow": "https://stackoverflow.com",
    "stack overflow": "https://stackoverflow.com",
    "amazon": "https://www.amazon.com",
}

_KNOWN_APPS: Dict[str, str] = {
    "chrome": "chrome",
    "google chrome": "chrome",
    "edge": "edge",
    "microsoft edge": "edge",
    "firefox": "firefox",
    "brave": "brave",
    "notepad": "notepad",
    "calculator": "calculator",
    "calc": "calculator",
    "file explorer": "explorer",
    "explorer": "explorer",
    "files": "explorer",
    "cmd": "cmd",
    "command prompt": "cmd",
    "powershell": "powershell",
    "terminal": "terminal",
    "windows terminal": "terminal",
    "vscode": "vscode",
    "vs code": "vscode",
    "visual studio code": "vscode",
    "paint": "paint",
    "task manager": "task manager",
    "settings": "settings",
    "word": "word",
    "excel": "excel",
    "powerpoint": "powerpoint",
    "spotify": "spotify",
    "discord": "discord",
    "snipping tool": "snipping tool",
}

_MULTI_STEP_HINTS = (
    "organise", "organize", "sort", "find", "search", "delete", "remove",
    "rename", "move", "summarize", "summarise", "read", "list all", "inside",
    "how many", "duplicate", "clean", "check", "tell me", "what is in",
    "what's in", "whats in",
)


@dataclass
class FastActionResult:
    tool_name: str
    args: Dict[str, object]
    reply: str
    success: bool
    summary: str


def _clean_text(text: str) -> str:
    cleaned = text.strip().lower()
    cleaned = re.sub(r"[?!.,]+$", "", cleaned).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned


def _extract_last_folder_context(recent_messages: List[Dict[str, object]]) -> Optional[str]:
    """Detect if the previous conversation just mentioned a known user folder."""
    for msg in reversed(recent_messages[-4:]):
        content = str(msg.get("content", "")).lower()
        for key in ("downloads", "documents", "desktop", "pictures", "videos", "music"):
            if key in content:
                return key
    return None


def try_fast_action(
    user_text: str,
    registry: ToolRegistry,
    recent_messages: List[Dict[str, object]] | None = None,
) -> Optional[FastActionResult]:
    """Execute an unambiguous command immediately, or return None to use Ollama."""
    raw = _clean_text(user_text)
    if not raw:
        return None

    # 1. Contextual follow-up like "no open it" / "open it" after discussing Downloads
    if re.fullmatch(r"(?:no[,]?\s+|please\s+|just\s+|actually\s+)?open\s+it(?:\s+please)?", raw):
        folder = _extract_last_folder_context(recent_messages or [])
        if folder:
            res = registry.execute("open_folder", {"path": folder})
            if res.success:
                label = folder.title()
                return FastActionResult(
                    "open_folder",
                    {"path": folder},
                    f"On it! Opening your **{label}** folder 📂",
                    True,
                    res.summary,
                )

    # 2. Recent downloads shortcut
    if re.fullmatch(r"(?:show|list|get|check|find)?\s*(?:my\s+)?recent\s+downloads", raw):
        res = registry.execute("find_recent_downloads", {"limit": 10})
        if res.success and isinstance(res.data, dict):
            files = res.data.get("files", [])
            if not files:
                reply = "Your Downloads folder looks empty!"
            else:
                lines = [f"• **{f['name']}** ({f['size_human']})" for f in files[:10]]
                reply = f"Here are your **{len(files)}** most recent downloads:\n" + "\n".join(lines)
            return FastActionResult("find_recent_downloads", {"limit": 10}, reply, True, res.summary)

    # 3. Open running apps list shortcut
    if re.fullmatch(
        r"(?:what|which)\s+(?:apps?|applications?|windows?|programs?)\s+(?:are|is)\s+(?:open|running)"
        r"|list\s+(?:open|running)\s+(?:apps?|windows?)",
        raw,
    ):
        res = registry.execute("list_running_apps", {})
        if res.success and isinstance(res.data, dict):
            wins = res.data.get("windows", [])
            if not wins:
                reply = "I didn't see any visible desktop windows open right now."
            else:
                lines = [f"• **{w['title']}**" + (f" (`{w['process']}`)" if w.get("process") else "") for w in wins[:12]]
                reply = f"You have **{len(wins)}** window(s) open:\n" + "\n".join(lines)
            return FastActionResult("list_running_apps", {}, reply, True, res.summary)

    # Skip fast path if user asks for multi-step file operations
    if any(hint in raw for hint in _MULTI_STEP_HINTS):
        return None

    # 4. "open <browser> and go to <site>" or "open <site> in <browser>"
    m_combo = re.fullmatch(
        r"(?:please\s+)?(?:open|launch)\s+(chrome|google chrome|edge|microsoft edge|firefox|brave)"
        r"\s+(?:and\s+)?(?:go\s+to|open|visit|navigate\s+to)\s+(.+)",
        raw,
    )
    if not m_combo:
        m_combo = re.fullmatch(
            r"(?:please\s+)?(?:open|go\s+to|visit)\s+(.+?)\s+(?:in|on|with)\s+"
            r"(chrome|google chrome|edge|microsoft edge|firefox|brave)",
            raw,
        )
        if m_combo:
            site_raw, browser_raw = m_combo.group(1).strip(), m_combo.group(2).strip()
        else:
            site_raw, browser_raw = "", ""
    else:
        browser_raw, site_raw = m_combo.group(1).strip(), m_combo.group(2).strip()

    if site_raw and browser_raw:
        url = _KNOWN_SITES.get(site_raw, site_raw)
        browser = _KNOWN_APPS.get(browser_raw, browser_raw)
        res = registry.execute("open_website", {"url": url, "browser": browser})
        site_label = site_raw.title() if site_raw in _KNOWN_SITES else site_raw
        return FastActionResult(
            "open_website",
            {"url": url, "browser": browser},
            f"On it! Opening **{site_label}** in {browser.title()} ✨" if res.success else res.summary,
            res.success,
            res.summary,
        )

    # 5. Direct "open/show/launch <folder|site|app>"
    m_open = re.fullmatch(r"(?:please\s+)?(?:open|launch|start|show|go\s+to)\s+(?:the\s+)?(.+?)(?:\s+please)?", raw)
    if m_open:
        target = m_open.group(1).strip()

        # Check user folders FIRST ("open downloads" MUST open Explorer!)
        if target in _FOLDER_ALIASES:
            folder_key = _FOLDER_ALIASES[target]
            res = registry.execute("open_folder", {"path": folder_key})
            return FastActionResult(
                "open_folder",
                {"path": folder_key},
                f"On it! Opening your **{folder_key.title()}** folder 📂" if res.success else res.summary,
                res.success,
                res.summary,
            )

        # Check known websites or explicit domains
        if target in _KNOWN_SITES or (
            re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:/\S*)?", target)
            and not target.endswith((".exe", ".txt", ".pdf", ".docx", ".py", ".png", ".jpg"))
        ):
            url = _KNOWN_SITES.get(target, target)
            res = registry.execute("open_website", {"url": url})
            label = target.title() if target in _KNOWN_SITES else target
            return FastActionResult(
                "open_website",
                {"url": url},
                f"On it! Opening **{label}** 🌐" if res.success else res.summary,
                res.success,
                res.summary,
            )

        # Check known Windows apps
        if target in _KNOWN_APPS:
            app_name = _KNOWN_APPS[target]
            res = registry.execute("open_application", {"app_name": app_name})
            nice = "Google Chrome" if app_name == "chrome" else app_name.title()
            return FastActionResult(
                "open_application",
                {"app_name": app_name},
                f"On it! Opening **{nice}**... ✨" if res.success else res.summary,
                res.success,
                res.summary,
            )

    # 6. Direct "switch to <app>"
    m_switch = re.fullmatch(r"(?:please\s+)?(?:switch|go)\s+to\s+(.+)", raw)
    if m_switch:
        app_target = m_switch.group(1).strip()
        if app_target in _KNOWN_APPS:
            res = registry.execute("switch_to_application", {"app_name": app_target})
            return FastActionResult(
                "switch_to_application",
                {"app_name": app_target},
                res.summary,
                res.success,
                res.summary,
            )

    return None


def select_relevant_tools(user_text: str, registry: ToolRegistry) -> List[Dict[str, object]]:
    """Return a compact, focused subset of tool schemas for faster Ollama inference.

    Sending 5-8 relevant schemas instead of all 28 cuts prompt prefill time
    dramatically on local 3B models while improving tool-selection accuracy.
    """
    low = user_text.lower()
    categories: set[str] = set()

    if any(w in low for w in (
        "file", "folder", "download", "desktop", "document", "pdf", "docx",
        "txt", "rename", "move", "organise", "organize", "duplicate", "create",
        "read", "summarize", "summarise", "find", "locate", "directory", "path",
    )):
        categories.add("files")

    if any(w in low for w in (
        "open", "launch", "start", "close", "quit", "kill", "switch", "window",
        "app", "chrome", "edge", "firefox", "notepad", "calc", "vscode", "code",
        "spotify", "discord", "explorer", "terminal", "cmd", "powershell",
        "command", "run", "youtube", "website", "site", "url",
    )):
        categories.add("computer")

    if any(w in low for w in (
        "search", "google", "web", "internet", "online", "look up", "lookup",
        "news", "weather", "http", "www", ".com", ".org", "webpage", "browse",
        "latest", "who is", "what is the", "price of",
    )):
        categories.add("browser")

    if any(w in low for w in ("screen", "screenshot", "capture", "active window", "looking at", "what's on my")):
        categories.add("screen")

    if any(w in low for w in ("remember", "forget", "memory", "prefer", "preference", "my name", "note that", "save this")):
        categories.add("memory")

    # Pure casual chat / general Q&A needs ZERO tool schemas -> ultra fast!
    if not categories:
        return []

    selected: List[Dict[str, object]] = []
    for spec in registry.list_tools():
        if spec.category in categories:
            # Skip duplicate alias if already included in computer
            if spec.name == "open_url_in_browser" and "computer" in categories:
                continue
            selected.append(spec.to_ollama_schema())
    return selected

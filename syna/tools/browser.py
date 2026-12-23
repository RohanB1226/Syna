"""Browser and internet assistance module (kept separate from the core AI brain)."""

from __future__ import annotations

import html
import re
from abc import ABC, abstractmethod
from html.parser import HTMLParser
from typing import Any, Dict, List
from urllib.parse import parse_qs, unquote, urlparse

import requests

from syna.core.logger import get_logger
from syna.tools.base import ToolRegistry, ToolResult, ToolSpec
from syna.tools.computer import open_website_impl

log = get_logger("tools.browser")

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    )
}


class _ReadableTextParser(HTMLParser):
    """Minimal stdlib HTML -> clean readable text extractor."""

    _SKIP_TAGS = {"script", "style", "noscript", "svg", "nav", "footer", "header"}

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._chunks: List[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in self._SKIP_TAGS:
            self._skip_depth += 1
        elif tag.lower() in ("p", "br", "div", "li", "h1", "h2", "h3", "h4", "tr"):
            self._chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in self._SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            stripped = data.strip()
            if stripped:
                self._chunks.append(stripped + " ")

    def get_text(self) -> str:
        raw = "".join(self._chunks)
        raw = re.sub(r"[ \t]+", " ", raw)
        raw = re.sub(r"\n{3,}", "\n\n", raw)
        return raw.strip()


class _DDGResultParser(HTMLParser):
    """Parse DuckDuckGo HTML search results without external packages."""

    def __init__(self) -> None:
        super().__init__()
        self.results: List[Dict[str, str]] = []
        self._in_title_link = False
        self._in_snippet = False
        self._current: Dict[str, str] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {k: (v or "") for k, v in attrs}
        cls = attr_map.get("class", "")
        if tag == "a" and "result__a" in cls:
            self._in_title_link = True
            href = attr_map.get("href", "")
            # Unwrap DDG redirect URLs if present
            if "uddg=" in href:
                parsed = parse_qs(urlparse(href).query)
                if "uddg" in parsed:
                    href = unquote(parsed["uddg"][0])
            self._current = {"title": "", "url": href, "snippet": ""}
        elif tag in ("a", "div") and "result__snippet" in cls:
            self._in_snippet = True

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._in_title_link:
            self._in_title_link = False
            if self._current.get("title") and self._current.get("url"):
                self.results.append(self._current)
        elif tag in ("a", "div") and self._in_snippet:
            self._in_snippet = False

    def handle_data(self, data: str) -> None:
        if self._in_title_link:
            self._current["title"] += data
        elif self._in_snippet and self.results:
            self.results[-1]["snippet"] += data


class BrowserAutomationAdapter(ABC):
    """Extension interface for future Playwright/Selenium interactive automation.

    Implementations MUST require explicit user confirmation before submitting
    forms, making purchases, or sending sensitive information.
    """

    @abstractmethod
    def navigate(self, url: str) -> ToolResult:
        raise NotImplementedError

    @abstractmethod
    def extract_page_summary(self, url: str) -> ToolResult:
        raise NotImplementedError

    @abstractmethod
    def fill_form(self, url: str, fields: Dict[str, str], submit: bool = False) -> ToolResult:
        raise NotImplementedError


def web_search(query: str, max_results: int = 5) -> List[Dict[str, str]]:
    """Search the web via DuckDuckGo's lightweight HTML endpoint."""
    resp = requests.get(
        "https://html.duckduckgo.com/html/",
        params={"q": query},
        headers=_HEADERS,
        timeout=15,
    )
    resp.raise_for_status()
    parser = _DDGResultParser()
    parser.feed(resp.text)
    cleaned: List[Dict[str, str]] = []
    for item in parser.results[:max_results]:
        cleaned.append(
            {
                "title": html.unescape(item["title"]).strip(),
                "url": item["url"].strip(),
                "snippet": html.unescape(item["snippet"]).strip(),
            }
        )
    return cleaned


def fetch_webpage_text(url: str, max_chars: int = 4000) -> str:
    """Fetch a webpage and extract clean readable text."""
    target = url.strip()
    if not target.startswith(("http://", "https://")):
        target = f"https://{target}"
    resp = requests.get(target, headers=_HEADERS, timeout=15)
    resp.raise_for_status()
    parser = _ReadableTextParser()
    parser.feed(resp.text)
    return parser.get_text()[:max_chars]


def register_browser_tools(registry: ToolRegistry) -> None:
    """Register internet & browser assistance tools."""

    def handle_web_search(args: Dict[str, Any]) -> ToolResult:
        query = str(args.get("query", "")).strip()
        max_results = min(int(args.get("max_results", 5) or 5), 10)
        if not query:
            return ToolResult(False, "Please provide a search query.")
        try:
            results = web_search(query, max_results=max_results)
        except Exception as exc:
            return ToolResult(
                False,
                f"Web search failed: {exc}",
                error=str(exc),
            )
        if not results:
            return ToolResult(True, f"No search results found for '{query}'.", {"results": []})
        return ToolResult(
            True,
            f"Found {len(results)} web result(s) for '{query}'.",
            {"query": query, "results": results},
        )

    def handle_fetch_webpage(args: Dict[str, Any]) -> ToolResult:
        url = str(args.get("url", "")).strip()
        max_chars = min(int(args.get("max_chars", 4000) or 4000), 10000)
        if not url:
            return ToolResult(False, "No URL provided.")
        try:
            text = fetch_webpage_text(url, max_chars=max_chars)
        except Exception as exc:
            return ToolResult(False, f"Couldn't fetch '{url}': {exc}", error=str(exc))
        return ToolResult(
            True,
            f"Extracted {len(text)} characters from '{url}'.",
            {"url": url, "content": text},
        )

    def handle_search_and_open(args: Dict[str, Any]) -> ToolResult:
        url = str(args.get("url", "")).strip()
        browser = str(args.get("browser", "")).strip()
        ok, msg = open_website_impl(url, browser)
        return ToolResult(ok, msg, {"url": url, "browser": browser or "default"})

    registry.register(ToolSpec(
        name="web_search",
        description="Search the internet using DuckDuckGo and return titles, URLs, and snippets.",
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query."},
                "max_results": {"type": "integer", "description": "Max results (default 5)."},
            },
            "required": ["query"],
        },
        handler=handle_web_search,
        category="browser",
    ))

    registry.register(ToolSpec(
        name="fetch_webpage_text",
        description="Fetch a webpage URL and extract readable text so SYNA can summarize or answer questions about it.",
        parameters={
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "Webpage URL to read."},
                "max_chars": {"type": "integer", "description": "Max characters (default 4000)."},
            },
            "required": ["url"],
        },
        handler=handle_fetch_webpage,
        category="browser",
    ))

    # Convenience alias for browsing directly
    registry.register(ToolSpec(
        name="open_url_in_browser",
        description="Open a URL directly in a browser window.",
        parameters={
            "type": "object",
            "properties": {
                "url": {"type": "string"},
                "browser": {"type": "string"},
            },
            "required": ["url"],
        },
        handler=handle_search_and_open,
        category="browser",
    ))

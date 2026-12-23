"""Ollama HTTP API client with tool-call extraction fallback."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import requests

from syna.config import SynaConfig
from syna.core.logger import get_logger

log = get_logger("brain.ollama")


@dataclass
class OllamaStatus:
    """Health check status for the local Ollama service."""

    reachable: bool
    model_available: bool
    models: List[str]
    message: str


@dataclass
class ParsedToolCall:
    """Normalised tool invocation requested by the LLM."""

    name: str
    arguments: Dict[str, Any]


class OllamaClient:
    """Communicates with Ollama's /api/chat endpoint using requests."""

    def __init__(self, config: SynaConfig) -> None:
        self.config = config

    def check_health(self) -> OllamaStatus:
        """Check whether Ollama is reachable and the configured model is installed."""
        tags_url = f"{self.config.ollama_base_url}/api/tags"
        try:
            resp = requests.get(tags_url, timeout=5)
            resp.raise_for_status()
            payload = resp.json()
            models = [m.get("name", "") for m in payload.get("models", []) if m.get("name")]
            target = self.config.ollama_model
            available = any(
                m == target or m.startswith(f"{target}:") or target == m.split(":")[0]
                for m in models
            )
            if not available and target in models:
                available = True
            if available:
                msg = f"Connected to Ollama ({target} ready)"
            else:
                msg = (
                    f"Ollama is running, but model '{target}' was not found. "
                    f"Run: ollama pull {target}"
                )
            return OllamaStatus(True, available, models, msg)
        except requests.ConnectionError:
            return OllamaStatus(
                False,
                False,
                [],
                "Ollama isn't running. Start Ollama and try again.",
            )
        except Exception as exc:
            return OllamaStatus(False, False, [], f"Ollama check failed: {exc}")

    def warmup(self) -> None:
        """Load the model into memory right away so the first chat reply is snappy."""
        try:
            requests.post(
                self.config.ollama_url,
                json={
                    "model": self.config.ollama_model,
                    "messages": [{"role": "user", "content": "hi"}],
                    "stream": False,
                    "keep_alive": "30m",
                    "options": {"num_predict": 1, "num_ctx": 2048},
                },
                timeout=30,
            )
        except Exception as exc:
            log.debug("Ollama warmup skipped: %s", exc)

    def chat(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """Send a tuned chat request to Ollama /api/chat with keep_alive & compact context."""
        payload: Dict[str, Any] = {
            "model": self.config.ollama_model,
            "messages": messages,
            "stream": False,
            "keep_alive": "30m",
            "options": {
                "temperature": self.config.temperature,
                "num_ctx": 2048,
                "num_predict": 320,
            },
        }
        if tools:
            payload["tools"] = tools

        log.debug(
            "POST %s (model=%s, messages=%d, tools=%d)",
            self.config.ollama_url,
            self.config.ollama_model,
            len(messages),
            len(tools or []),
        )
        resp = requests.post(
            self.config.ollama_url,
            json=payload,
            timeout=self.config.request_timeout_seconds,
        )
        resp.raise_for_status()
        data = resp.json()
        return data.get("message", {})

    def chat_stream(
        self,
        messages: List[Dict[str, Any]],
        on_token,
        should_stop=None,
    ) -> str:
        """Stream a plain-text reply token-by-token so responses feel instant."""
        payload: Dict[str, Any] = {
            "model": self.config.ollama_model,
            "messages": messages,
            "stream": True,
            "keep_alive": "30m",
            "options": {
                "temperature": self.config.temperature,
                "num_ctx": 2048,
                "num_predict": 360,
            },
        }
        full_parts: List[str] = []
        with requests.post(
            self.config.ollama_url,
            json=payload,
            stream=True,
            timeout=self.config.request_timeout_seconds,
        ) as resp:
            resp.raise_for_status()
            for raw_line in resp.iter_lines(decode_unicode=True):
                if should_stop and should_stop():
                    break
                if not raw_line:
                    continue
                try:
                    chunk = json.loads(raw_line)
                except json.JSONDecodeError:
                    continue
                token = str(chunk.get("message", {}).get("content", ""))
                if token:
                    full_parts.append(token)
                    on_token("".join(full_parts))
                if chunk.get("done"):
                    break
        return "".join(full_parts).strip()


def extract_tool_calls(
    message: Dict[str, Any],
    known_tool_names: set[str],
) -> Tuple[List[ParsedToolCall], str]:
    """Extract structured tool calls from Ollama response (with JSON text fallback).

    Returns (tool_calls, cleaned_content_text).
    """
    content = str(message.get("content") or "").strip()
    raw_calls = message.get("tool_calls") or []
    parsed: List[ParsedToolCall] = []

    if isinstance(raw_calls, list) and raw_calls:
        for item in raw_calls:
            func = item.get("function", {}) if isinstance(item, dict) else {}
            name = str(func.get("name", "")).strip()
            args = func.get("arguments", {})
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except json.JSONDecodeError:
                    args = {}
            if name and isinstance(args, dict):
                parsed.append(ParsedToolCall(name=name, arguments=args))
        return parsed, content

    # Fallback: smaller local models occasionally emit a JSON tool call inside text
    if content:
        candidates = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", content, re.DOTALL)
        if not candidates and content.startswith("{") and content.endswith("}"):
            candidates = [content]
        for block in candidates:
            try:
                obj = json.loads(block)
            except json.JSONDecodeError:
                continue
            if not isinstance(obj, dict):
                continue
            name = str(obj.get("name") or obj.get("tool") or "").strip()
            args = obj.get("arguments") or obj.get("parameters") or {}
            if name in known_tool_names and isinstance(args, dict):
                parsed.append(ParsedToolCall(name=name, arguments=args))
        if parsed:
            return parsed, ""

    return [], content

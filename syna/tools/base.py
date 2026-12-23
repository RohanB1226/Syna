"""Base classes and registry for SYNA's tool-execution system."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from syna.core.logger import get_logger

log = get_logger("tools")


@dataclass
class ToolResult:
    """Standardised output from executing a tool."""

    success: bool
    summary: str
    data: Any = None
    error: str = ""

    def to_message_content(self, max_chars: int = 2200) -> str:
        """Serialize result cleanly for feeding back into Ollama."""
        payload: Dict[str, Any] = {
            "success": self.success,
            "summary": self.summary,
        }
        if self.data is not None:
            payload["data"] = self.data
        if self.error:
            payload["error"] = self.error
        text = json.dumps(payload, indent=2, ensure_ascii=False, default=str)
        if len(text) > max_chars:
            text = text[:max_chars] + "\n... [truncated]"
        return text


@dataclass
class ConfirmationPreview:
    """Human-readable preview displayed in the confirmation card."""

    title: str
    details: str
    items: List[str] = field(default_factory=list)


ConfirmationBuilder = Callable[[Dict[str, Any]], Optional[ConfirmationPreview]]
ToolHandler = Callable[[Dict[str, Any]], ToolResult]


@dataclass
class ToolSpec:
    """Declarative specification of a callable SYNA tool."""

    name: str
    description: str
    parameters: Dict[str, Any]
    handler: ToolHandler
    category: str = "general"
    risk_level: str = "safe"  # "safe" | "confirm" | "dangerous"
    confirm_builder: Optional[ConfirmationBuilder] = None

    def to_ollama_schema(self) -> Dict[str, Any]:
        """Export tool definition in Ollama / OpenAI function-calling format."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


class ToolRegistry:
    """Central registry separating AI reasoning from Python execution."""

    def __init__(self) -> None:
        self._tools: Dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        if spec.name in self._tools:
            log.warning("Overwriting existing tool registration: %s", spec.name)
        self._tools[spec.name] = spec

    def get(self, name: str) -> Optional[ToolSpec]:
        return self._tools.get(name)

    def list_tools(self) -> List[ToolSpec]:
        return list(self._tools.values())

    def ollama_schemas(self) -> List[Dict[str, Any]]:
        return [spec.to_ollama_schema() for spec in self._tools.values()]

    def build_confirmation(
        self, name: str, args: Dict[str, Any]
    ) -> Optional[ConfirmationPreview]:
        """Return a ConfirmationPreview if the call requires explicit user approval."""
        spec = self._tools.get(name)
        if spec is None:
            return None
        if spec.confirm_builder is not None:
            return spec.confirm_builder(args)
        if spec.risk_level in ("confirm", "dangerous"):
            pretty_args = ", ".join(f"{k}={v!r}" for k, v in args.items())
            return ConfirmationPreview(
                title=f"Allow {spec.name}?",
                details=spec.description,
                items=[pretty_args] if pretty_args else [],
            )
        return None

    def execute(self, name: str, args: Dict[str, Any]) -> ToolResult:
        """Execute a registered tool safely with exception isolation."""
        spec = self._tools.get(name)
        if spec is None:
            return ToolResult(
                success=False,
                summary=f"Unknown tool '{name}'.",
                error=f"Tool '{name}' is not registered.",
            )
        if not isinstance(args, dict):
            return ToolResult(
                success=False,
                summary=f"Invalid arguments for '{name}'.",
                error="Arguments must be a JSON object.",
            )
        try:
            log.info("Executing tool '%s' with args=%s", name, args)
            result = spec.handler(args)
            log.info("Tool '%s' finished (success=%s): %s", name, result.success, result.summary)
            return result
        except Exception as exc:
            log.exception("Tool '%s' crashed", name)
            return ToolResult(
                success=False,
                summary=f"Error running '{name}': {exc}",
                error=str(exc),
            )

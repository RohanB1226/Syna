"""Background Qt agent worker with instant fast-path + smart dynamic tool routing."""

from __future__ import annotations

import threading
from typing import Any, Dict, List, Optional

import requests
from PySide6.QtCore import QThread, Signal

from syna.brain.fast_actions import select_relevant_tools, try_fast_action
from syna.brain.ollama_client import OllamaClient, extract_tool_calls
from syna.brain.personality import build_system_prompt
from syna.config import SynaConfig
from syna.core.logger import get_logger
from syna.memory.store import MemoryStore
from syna.tools.base import ToolRegistry, ToolResult

log = get_logger("brain.agent")


class AgentWorker(QThread):
    """Runs one user turn off the UI thread with instant fast-path, streaming & approvals."""

    status_changed = Signal(str)
    tool_started = Signal(str, dict)
    tool_finished = Signal(str, bool, str)
    confirmation_requested = Signal(str, str, str, list)  # req_id, title, details, items
    stream_update = Signal(str)
    response_ready = Signal(str)
    error_occurred = Signal(str)

    def __init__(
        self,
        user_text: str,
        config: SynaConfig,
        memory: MemoryStore,
        registry: ToolRegistry,
        session_history: Optional[List[Dict[str, Any]]] = None,
        parent: Any = None,
    ) -> None:
        super().__init__(parent)
        self.user_text = user_text
        self.config = config
        self.memory = memory
        self.registry = registry
        self.session_history = list(session_history) if session_history else []
        self.client = OllamaClient(config)

        self._cancelled = False
        self._confirm_event = threading.Event()
        self._confirm_decision = False
        self._pending_req_id: Optional[str] = None

    def cancel(self) -> None:
        self._cancelled = True
        self._confirm_decision = False
        self._confirm_event.set()

    def resolve_confirmation(self, req_id: str, approved: bool) -> None:
        if self._pending_req_id == req_id:
            self._confirm_decision = bool(approved)
            self._confirm_event.set()

    def _build_messages(self) -> List[Dict[str, Any]]:
        system_prompt = build_system_prompt(self.config, self.memory)
        messages: List[Dict[str, Any]] = [{"role": "system", "content": system_prompt}]
        # Strictly use ONLY the active conversation's history (never bleed old chats!)
        history_limit = min(self.config.max_history_messages, 8)
        history = self.session_history[-history_limit:]
        for item in history:
            role = item.get("role")
            if role in ("user", "assistant"):
                messages.append({"role": role, "content": str(item.get("content", ""))})
        if not history or history[-1].get("role") != "user" or history[-1].get("content") != self.user_text:
            messages.append({"role": "user", "content": self.user_text})
        return messages

    def _await_confirmation(self, req_id: str, title: str, details: str, items: List[str]) -> bool:
        self._pending_req_id = req_id
        self._confirm_decision = False
        self._confirm_event.clear()
        self.confirmation_requested.emit(req_id, title, details, items)
        self.status_changed.emit("Waiting for your okay...")
        self._confirm_event.wait()
        self._pending_req_id = None
        return (not self._cancelled) and self._confirm_decision

    def run(self) -> None:
        try:
            prior_messages = self.session_history[-6:]

            # 1. Instant fast-path for unambiguous desktop commands (<0.1s!)
            fast = try_fast_action(self.user_text, self.registry, recent_messages=prior_messages)
            if fast is not None:
                self.tool_started.emit(fast.tool_name, fast.args)
                self.tool_finished.emit(fast.tool_name, fast.success, fast.summary)
                self.response_ready.emit(fast.reply)
                return

            messages = self._build_messages()
            schemas = select_relevant_tools(self.user_text, self.registry)
            known_names = {s.name for s in self.registry.list_tools()}

            # 2. Pure chat (no tool keywords) -> stream immediately for snappy feel!
            if not schemas:
                self.status_changed.emit("Thinking...")
                streamed = self.client.chat_stream(
                    messages=messages,
                    on_token=self.stream_update.emit,
                    should_stop=lambda: self._cancelled,
                )
                if self._cancelled:
                    self.response_ready.emit("Cancelled that!")
                    return
                final_reply = streamed or "I'm here! How can I help?"
                self.response_ready.emit(final_reply)
                return

            # 3. Tool-enabled agentic loop using compact focused tool schemas
            final_reply = ""
            max_steps = max(1, int(self.config.max_agent_steps))

            for step in range(max_steps):
                if self._cancelled:
                    self.response_ready.emit("Cancelled that!")
                    return

                self.status_changed.emit("Thinking..." if step == 0 else "Finishing up...")
                assistant_msg = self.client.chat(messages=messages, tools=schemas)

                if self._cancelled:
                    self.response_ready.emit("Cancelled that!")
                    return

                calls, content = extract_tool_calls(assistant_msg, known_names)

                if not calls:
                    final_reply = content or "I'm not sure how to answer that yet — could you rephrase?"
                    break

                messages.append(
                    {
                        "role": "assistant",
                        "content": content,
                        "tool_calls": [
                            {"function": {"name": c.name, "arguments": c.arguments}}
                            for c in calls
                        ],
                    }
                )

                for idx, call in enumerate(calls):
                    if self._cancelled:
                        self.response_ready.emit("Cancelled that!")
                        return

                    if call.name not in known_names:
                        result = ToolResult(
                            False,
                            f"Tool '{call.name}' is not available.",
                            error="Unknown tool",
                        )
                    else:
                        preview = self.registry.build_confirmation(call.name, call.arguments)
                        if preview is not None:
                            req_id = f"{step}_{idx}_{call.name}"
                            approved = self._await_confirmation(
                                req_id, preview.title, preview.details, preview.items
                            )
                            if not approved:
                                result = ToolResult(
                                    False,
                                    f"User cancelled '{call.name}'. No changes were made.",
                                )
                                self.tool_finished.emit(call.name, False, "Cancelled by user")
                                messages.append(
                                    {"role": "tool", "content": result.to_message_content()}
                                )
                                continue

                        self.status_changed.emit(f"Running {call.name.replace('_', ' ')}...")
                        self.tool_started.emit(call.name, call.arguments)
                        result = self.registry.execute(call.name, call.arguments)
                        self.tool_finished.emit(call.name, result.success, result.summary)

                    messages.append({"role": "tool", "content": result.to_message_content()})

                # After a direct single action like open_folder/open_app/open_website succeeds,
                # reply instantly without burning another 20-40s LLM round-trip!
                if len(calls) == 1 and calls[0].name in (
                    "open_folder",
                    "open_file",
                    "open_application",
                    "open_website",
                    "open_url_in_browser",
                    "switch_to_application",
                    "close_application",
                    "create_folder",
                    "rename_file",
                ):
                    if result.success:
                        final_reply = f"Done! {result.summary} ✨"
                        break
            else:
                self.status_changed.emit("Wrapping up...")
                final_reply = self.client.chat_stream(
                    messages=messages,
                    on_token=self.stream_update.emit,
                    should_stop=lambda: self._cancelled,
                ) or "All done!"

            self.response_ready.emit(final_reply)

        except requests.ConnectionError:
            self.error_occurred.emit(
                f"I can't reach Ollama at {self.config.ollama_url}. "
                f"Start Ollama and make sure `{self.config.ollama_model}` is pulled."
            )
        except requests.HTTPError as exc:
            detail = exc.response.text[:200] if exc.response is not None else ""
            self.error_occurred.emit(
                f"Ollama returned an error ({exc}). Check `{self.config.ollama_model}`. {detail}"
            )
        except requests.Timeout:
            self.error_occurred.emit(
                "Ollama took too long to respond. Try a simpler request or increase timeout in Settings."
            )
        except Exception as exc:
            log.exception("Agent worker crashed")
            self.error_occurred.emit(f"Something went wrong: {exc}")

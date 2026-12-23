"""SYNA's AI brain package (Ollama client, personality, and agent loop)."""

from syna.brain.agent import AgentWorker
from syna.brain.ollama_client import OllamaClient, OllamaStatus
from syna.brain.personality import build_system_prompt

__all__ = [
    "AgentWorker",
    "OllamaClient",
    "OllamaStatus",
    "build_system_prompt",
]

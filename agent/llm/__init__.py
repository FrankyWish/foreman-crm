"""Factory: pick the live client when a key is configured, else scripted."""
from __future__ import annotations

from django.conf import settings

from agent.llm.base import AssistantTurn, LLMClient, ToolUse
from agent.llm.scripted import ScriptedClient

__all__ = ["AssistantTurn", "LLMClient", "ToolUse", "get_llm_client"]


def get_llm_client() -> LLMClient:
    if settings.ANTHROPIC_API_KEY:
        from agent.llm.anthropic_client import AnthropicClient

        return AnthropicClient(settings.ANTHROPIC_API_KEY, settings.AGENT_MODEL)
    return ScriptedClient()

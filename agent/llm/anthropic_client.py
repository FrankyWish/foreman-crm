"""Live Claude client. Maps the Messages API response into an AssistantTurn."""
from __future__ import annotations

from typing import Any

from agent.llm.base import AssistantTurn, ToolUse


class AnthropicClient:
    def __init__(self, api_key: str, model: str):
        # Imported lazily so the package isn't required when running scripted.
        import anthropic

        self._client = anthropic.Anthropic(api_key=api_key)
        self._model = model

    def complete(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> AssistantTurn:
        resp = self._client.messages.create(
            model=self._model,
            max_tokens=1024,
            system=system,
            messages=messages,
            tools=tools,
        )
        turn = AssistantTurn(stop_reason=resp.stop_reason or "end_turn")
        for block in resp.content:
            if block.type == "text":
                turn.text += block.text
            elif block.type == "tool_use":
                turn.tool_uses.append(
                    ToolUse(id=block.id, name=block.name, input=dict(block.input))
                )
        return turn

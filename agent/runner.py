"""
The support-agent runner.

Drives the tool-use loop: ask the model, run any tools it requests (scoped to the
tenant), feed results back, and repeat until it produces a final answer or hits
the turn budget. Every customer message, tool call, and reply is persisted, so
each conversation is fully auditable — important for a support product.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from django.conf import settings

from agent.llm import get_llm_client
from agent.models import Conversation, Message
from agent.tools import dispatch, get_tool_schemas

SYSTEM_PROMPT = (
    "You are Foreman, the AI support agent for a home-improvement contractor that "
    "uses ClosetCRM. Be warm, concise, and practical.\n"
    "- Answer questions about jobs, scheduling, warranties, and policies.\n"
    "- Always ground factual answers in tool results; never invent job statuses, "
    "prices, or policies. If a tool finds nothing, say so plainly.\n"
    "- Open a ticket for anything needing human follow-up, and escalate safety "
    "issues or upset customers.\n"
    "- Keep replies short enough to read on a phone."
)


@dataclass
class AgentReply:
    conversation_id: int
    text: str
    tool_calls: list[dict[str, Any]]
    escalated: bool


def _history_to_messages(conversation: Conversation) -> list[dict[str, Any]]:
    """Rebuild the Anthropic message list from stored user/assistant turns."""
    messages: list[dict[str, Any]] = []
    for msg in conversation.messages.filter(role__in=[Message.Role.USER, Message.Role.ASSISTANT]):
        if msg.content:
            messages.append({"role": msg.role, "content": msg.content})
    return messages


def run_agent(*, message: str, conversation: Conversation, customer=None) -> AgentReply:
    if customer is not None and conversation.customer_id is None:
        conversation.customer = customer
        conversation.save(update_fields=["customer", "updated_at"])

    Message.objects.create(conversation=conversation, role=Message.Role.USER, content=message)

    client = get_llm_client()
    tools = get_tool_schemas()
    messages = _history_to_messages(conversation)

    audit: list[dict[str, Any]] = []
    final_text = ""

    for _turn in range(settings.AGENT_MAX_TOOL_TURNS):
        turn = client.complete(system=SYSTEM_PROMPT, messages=messages, tools=tools)

        if not turn.wants_tools:
            final_text = turn.text or "Sorry, I didn't catch that — could you rephrase?"
            break

        # Record the assistant's tool-use turn in Anthropic format.
        assistant_content: list[dict[str, Any]] = []
        if turn.text:
            assistant_content.append({"type": "text", "text": turn.text})
        for tu in turn.tool_uses:
            assistant_content.append(
                {"type": "tool_use", "id": tu.id, "name": tu.name, "input": tu.input}
            )
        messages.append({"role": "assistant", "content": assistant_content})

        # Execute each requested tool inside the tenant scope and feed results back.
        tool_results: list[dict[str, Any]] = []
        for tu in turn.tool_uses:
            result = dispatch(tu.name, tu.input, conversation=conversation)
            audit.append({"tool": tu.name, "input": tu.input, "result": result})
            tool_results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": tu.id,
                    "content": json.dumps(result),
                }
            )
        messages.append({"role": "user", "content": tool_results})
    else:
        final_text = (
            "I'm having trouble completing that automatically — I'll get a human "
            "teammate to follow up with you."
        )

    conversation.refresh_from_db(fields=["is_escalated"])
    Message.objects.create(
        conversation=conversation,
        role=Message.Role.ASSISTANT,
        content=final_text,
        tool_calls=audit,
    )
    return AgentReply(
        conversation_id=conversation.pk,
        text=final_text,
        tool_calls=audit,
        escalated=conversation.is_escalated,
    )

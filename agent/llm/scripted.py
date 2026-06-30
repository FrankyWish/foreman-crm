"""
Deterministic stand-in for Claude.

Lets the entire app — including the live demo and the test suite — run without an
API key or network. It classifies the customer's message, calls the same tools
the real model would, and writes a grounded answer from the tool results. The
tool-use contract is identical to ``AnthropicClient`` so the runner is unaware of
which one it is talking to.
"""
from __future__ import annotations

import json
import re
from typing import Any

from agent.llm.base import AssistantTurn, ToolUse

_JOB_RE = re.compile(r"\b(JOB-\d+)\b", re.IGNORECASE)
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")

_ESCALATE_WORDS = ("lawyer", "sue", "terrible", "furious", "unacceptable", "refund now")
_TICKET_WORDS = ("complaint", "broken", "damaged", "reschedule", "cancel", "leak", "wrong")


class ScriptedClient:
    _counter = 0

    def _next_id(self) -> str:
        ScriptedClient._counter += 1
        return f"toolu_scripted_{ScriptedClient._counter}"

    # -- helpers ----------------------------------------------------------- #
    @staticmethod
    def _last_user_text(messages: list[dict[str, Any]]) -> str:
        for msg in reversed(messages):
            if msg["role"] == "user" and isinstance(msg["content"], str):
                return msg["content"]
        return ""

    @staticmethod
    def _pending_tool_results(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        last = messages[-1]
        if last["role"] != "user" or not isinstance(last["content"], list):
            return []
        out = []
        for block in last["content"]:
            if block.get("type") == "tool_result":
                payload = block.get("content")
                if isinstance(payload, list):  # [{"type":"text","text": "..."}]
                    payload = "".join(b.get("text", "") for b in payload)
                try:
                    out.append(json.loads(payload))
                except (TypeError, json.JSONDecodeError):
                    out.append({"raw": payload})
        return out

    # -- main -------------------------------------------------------------- #
    def complete(self, *, system, messages, tools) -> AssistantTurn:
        results = self._pending_tool_results(messages)
        if results:
            return AssistantTurn(text=self._answer_from_results(messages, results))
        return self._first_turn(messages)

    def _first_turn(self, messages) -> AssistantTurn:
        text = self._last_user_text(messages)
        low = text.lower()

        if any(w in low for w in _ESCALATE_WORDS):
            return self._call("escalate_to_human", {"reason": text[:200]})

        job = _JOB_RE.search(text)
        if job:
            return self._call("get_project_status", {"reference": job.group(1).upper()})

        if any(w in low for w in _TICKET_WORDS):
            email = _EMAIL_RE.search(text)
            args = {
                "subject": text[:60],
                "body": text,
                "priority": "high" if "urgent" in low else "normal",
            }
            if email:
                args["customer_email"] = email.group(0)
            return self._call("create_support_ticket", args)

        # Default: it's an informational question -> search the help center.
        return self._call("search_knowledge_base", {"query": text, "limit": 3})

    def _call(self, name: str, args: dict[str, Any]) -> AssistantTurn:
        return AssistantTurn(
            tool_uses=[ToolUse(id=self._next_id(), name=name, input=args)],
            stop_reason="tool_use",
        )

    def _answer_from_results(self, messages, results) -> str:
        res = results[0]
        if "results" in res:  # knowledge base
            if res.get("count"):
                top = res["results"][0]
                return (
                    f"Here's what I found: {top['title']}. {top['snippet'].strip()} "
                    "Let me know if you'd like more detail or want me to open a ticket."
                )
            return (
                "I couldn't find an article covering that. I can open a support "
                "ticket so a teammate can help — just say the word."
            )
        if res.get("found") and "project" in res:
            p = res["project"]
            sched = f" It's scheduled for {p['scheduled_for']}." if p["scheduled_for"] else ""
            return (
                f"Job {p['reference']} ({p['title']}) for {p['customer']} is currently "
                f"'{p['status']}'.{sched}"
            )
        if res.get("created"):
            return (
                f"I've opened ticket #{res['ticket_id']} for you — a team member will "
                "follow up shortly. Anything else I can help with?"
            )
        if res.get("escalated"):
            return (
                "I've flagged this for a human teammate who will reach out to you "
                "directly. Sorry for the trouble, and thanks for your patience."
            )
        if res.get("found") is False:
            return (
                "I couldn't find a matching record. Could you double-check the "
                "reference or email, or would you like me to open a ticket?"
            )
        return "Thanks — is there anything else I can help you with?"

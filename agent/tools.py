"""
Tools the support agent can call.

Each tool runs against the ORM through the tenant-scoped managers, so a tool can
only ever read or write the active tenant's rows — the isolation is enforced by
the data layer, not by trusting the model. Tools return plain JSON-serialisable
dicts that get fed back to the model as ``tool_result`` blocks.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from django.utils import timezone

from crm.models import Customer, KnowledgeArticle, Project, Ticket

_WORD = re.compile(r"[a-z0-9]+")


def _tokens(text: str) -> set[str]:
    return set(_WORD.findall(text.lower()))


@dataclass
class Tool:
    name: str
    description: str
    input_schema: dict[str, Any]
    handler: Callable[..., dict[str, Any]]

    def to_anthropic(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }


REGISTRY: dict[str, Tool] = {}


def tool(name: str, description: str, input_schema: dict[str, Any]):
    def decorator(func: Callable[..., dict[str, Any]]):
        REGISTRY[name] = Tool(name, description, input_schema, func)
        return func

    return decorator


def get_tool_schemas() -> list[dict[str, Any]]:
    return [t.to_anthropic() for t in REGISTRY.values()]


def dispatch(name: str, arguments: dict[str, Any], *, conversation=None) -> dict[str, Any]:
    """Execute a tool by name with model-supplied arguments."""
    spec = REGISTRY.get(name)
    if spec is None:
        return {"error": f"unknown tool '{name}'"}
    try:
        if name == "escalate_to_human":
            return spec.handler(conversation=conversation, **arguments)
        return spec.handler(**arguments)
    except TypeError as exc:
        return {"error": f"bad arguments for {name}: {exc}"}
    except Exception as exc:  # surface, don't crash the turn
        return {"error": f"{type(exc).__name__}: {exc}"}


# --------------------------------------------------------------------------- #
# Knowledge base (lightweight RAG retrieval)
# --------------------------------------------------------------------------- #
@tool(
    name="search_knowledge_base",
    description=(
        "Search the company help-center for articles relevant to a customer "
        "question. Use this before answering any 'how do I' / policy / pricing "
        "/ warranty question."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Natural-language search query."},
            "limit": {"type": "integer", "description": "Max articles (default 3)."},
        },
        "required": ["query"],
    },
)
def search_knowledge_base(query: str, limit: int = 3) -> dict[str, Any]:
    q_tokens = _tokens(query)
    scored: list[tuple[float, KnowledgeArticle]] = []
    for art in KnowledgeArticle.objects.filter(is_published=True):
        title_tokens = _tokens(art.title)
        body_tokens = _tokens(art.body + " " + art.tags)
        score = 2.0 * len(q_tokens & title_tokens) + len(q_tokens & body_tokens)
        if score:
            scored.append((score, art))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    hits = [
        {"title": a.title, "snippet": a.body[:400], "tags": a.tags}
        for _, a in scored[: max(1, limit)]
    ]
    return {"results": hits, "count": len(hits)}


# --------------------------------------------------------------------------- #
# Customer / project lookups
# --------------------------------------------------------------------------- #
@tool(
    name="lookup_customer",
    description="Find a customer by email (preferred) or name.",
    input_schema={
        "type": "object",
        "properties": {"query": {"type": "string"}},
        "required": ["query"],
    },
)
def lookup_customer(query: str) -> dict[str, Any]:
    qs = Customer.objects.filter(email__iexact=query)
    if not qs.exists():
        qs = Customer.objects.filter(name__icontains=query)
    customer = qs.first()
    if customer is None:
        return {"found": False}
    return {
        "found": True,
        "customer": {
            "name": customer.name,
            "email": customer.email,
            "phone": customer.phone,
            "open_projects": customer.projects.exclude(
                status__in=[Project.Status.COMPLETED, Project.Status.CANCELLED]
            ).count(),
        },
    }


@tool(
    name="get_project_status",
    description=(
        "Get the current status and schedule of a job by its reference "
        "code (e.g. JOB-1042)."
    ),
    input_schema={
        "type": "object",
        "properties": {"reference": {"type": "string"}},
        "required": ["reference"],
    },
)
def get_project_status(reference: str) -> dict[str, Any]:
    project = Project.objects.filter(reference__iexact=reference.strip()).first()
    if project is None:
        return {"found": False}
    return {
        "found": True,
        "project": {
            "reference": project.reference,
            "title": project.title,
            "category": project.get_category_display(),
            "status": project.get_status_display(),
            "scheduled_for": project.scheduled_for.isoformat() if project.scheduled_for else None,
            "completed_on": project.completed_on.isoformat() if project.completed_on else None,
            "customer": project.customer.name,
        },
    }


@tool(
    name="list_customer_projects",
    description="List all jobs belonging to a customer, found by email.",
    input_schema={
        "type": "object",
        "properties": {"email": {"type": "string"}},
        "required": ["email"],
    },
)
def list_customer_projects(email: str) -> dict[str, Any]:
    customer = Customer.objects.filter(email__iexact=email).first()
    if customer is None:
        return {"found": False}
    projects = [
        {
            "reference": p.reference,
            "title": p.title,
            "status": p.get_status_display(),
        }
        for p in customer.projects.all()
    ]
    return {"found": True, "projects": projects}


# --------------------------------------------------------------------------- #
# Actions
# --------------------------------------------------------------------------- #
@tool(
    name="create_support_ticket",
    description=(
        "Open a support ticket when the customer has an issue that needs a "
        "human follow-up (complaint, scheduling change, anything you cannot "
        "fully resolve from the knowledge base)."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "subject": {"type": "string"},
            "body": {"type": "string"},
            "priority": {
                "type": "string",
                "enum": ["low", "normal", "high", "urgent"],
            },
            "customer_email": {"type": "string"},
        },
        "required": ["subject", "body"],
    },
)
def create_support_ticket(
    subject: str, body: str, priority: str = "normal", customer_email: str | None = None
) -> dict[str, Any]:
    customer = None
    if customer_email:
        customer = Customer.objects.filter(email__iexact=customer_email).first()
    ticket = Ticket.objects.create(
        subject=subject,
        body=body,
        priority=priority if priority in dict(Ticket.Priority.choices) else "normal",
        customer=customer,
        opened_by_agent=True,
    )
    return {"created": True, "ticket_id": ticket.pk, "status": ticket.status}


@tool(
    name="escalate_to_human",
    description=(
        "Hand the conversation to a human agent. Use for safety issues, angry "
        "customers, or anything outside your scope. Always also tell the "
        "customer a human will follow up."
    ),
    input_schema={
        "type": "object",
        "properties": {"reason": {"type": "string"}},
        "required": ["reason"],
    },
)
def escalate_to_human(reason: str, conversation=None) -> dict[str, Any]:
    if conversation is not None:
        conversation.is_escalated = True
        conversation.save(update_fields=["is_escalated", "updated_at"])
        Ticket.objects.create(
            subject="Escalation from support agent",
            body=reason,
            priority="high",
            customer=conversation.customer,
            opened_by_agent=True,
        )
    return {"escalated": True, "reason": reason, "at": timezone.now().isoformat()}

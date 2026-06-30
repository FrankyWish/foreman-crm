from __future__ import annotations

import pytest

from agent.models import Conversation, Message
from agent.runner import run_agent
from crm.models import Ticket
from tenants.context import use_tenant

pytestmark = pytest.mark.django_db


def _run(tenant, message):
    with use_tenant(tenant):
        convo = Conversation.objects.create()
        return run_agent(message=message, conversation=convo)


def test_agent_reports_project_status(acme):
    reply = _run(acme, "What's the status of JOB-1042?")
    assert "JOB-1042" in reply.text
    assert "In progress" in reply.text
    assert reply.tool_calls[0]["tool"] == "get_project_status"


def test_agent_searches_knowledge_base(acme):
    reply = _run(acme, "How long is the cabinet warranty?")
    assert reply.tool_calls[0]["tool"] == "search_knowledge_base"
    assert "warranty" in reply.text.lower()


def test_agent_opens_ticket_for_problem(acme):
    reply = _run(acme, "My cabinet arrived broken, please help")
    assert reply.tool_calls[0]["tool"] == "create_support_ticket"
    with use_tenant(acme):
        assert Ticket.objects.filter(opened_by_agent=True).exists()


def test_agent_escalates_angry_customer(acme):
    reply = _run(acme, "This is unacceptable, I want to speak to a lawyer")
    assert reply.escalated is True
    assert reply.tool_calls[0]["tool"] == "escalate_to_human"


def test_agent_cannot_read_other_tenants_job(acme, brightbuild):
    # brightbuild's agent asks about acme's job -> must not be found.
    reply = _run(brightbuild, "status of JOB-1042?")
    assert reply.tool_calls[0]["result"]["found"] is False


def test_conversation_is_persisted(acme):
    reply = _run(acme, "How long is the cabinet warranty?")
    with use_tenant(acme):
        msgs = Message.objects.filter(conversation_id=reply.conversation_id)
        assert msgs.filter(role="user").exists()
        assert msgs.filter(role="assistant").exists()

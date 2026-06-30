from __future__ import annotations

import pytest

from accounts.models import ApiKey
from crm.models import Customer, KnowledgeArticle, Project
from tenants.context import use_tenant
from tenants.models import Tenant


@pytest.fixture
def acme(db):
    tenant = Tenant.objects.create(name="Acme Remodeling", slug="acme", plan="pro")
    with use_tenant(tenant):
        cust = Customer.objects.create(name="Dana Whitfield", email="dana@example.com")
        Project.objects.create(
            reference="JOB-1042", title="Master bath remodel", category="bath",
            status="in_progress", estimated_value=18500, customer=cust,
        )
        KnowledgeArticle.objects.create(
            title="Cabinet warranty",
            body="Cabinetry carries a 5-year limited warranty on defects.",
            tags="warranty,cabinet",
        )
    return tenant


@pytest.fixture
def brightbuild(db):
    tenant = Tenant.objects.create(name="BrightBuild", slug="brightbuild")
    with use_tenant(tenant):
        cust = Customer.objects.create(name="Priya Nair", email="priya@example.com")
        Project.objects.create(
            reference="JOB-7001", title="Garage epoxy", category="flooring",
            status="scheduled", estimated_value=4300, customer=cust,
        )
    return tenant


@pytest.fixture
def acme_key(acme):
    _, raw = ApiKey.generate(acme, "test")
    return raw


@pytest.fixture
def api(client):
    """Tiny helper around the Django test client for the agent endpoint."""
    import json

    def _post(message, tenant_slug, conversation_id=None, **extra):
        return client.post(
            "/api/v1/agent/chat",
            data=json.dumps({"message": message, "conversation_id": conversation_id}),
            content_type="application/json",
            HTTP_X_TENANT=tenant_slug,
            **extra,
        )

    return _post

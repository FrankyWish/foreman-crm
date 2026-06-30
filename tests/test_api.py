from __future__ import annotations

import json

import pytest

pytestmark = pytest.mark.django_db


def test_crm_requires_authentication(client, acme):
    assert client.get("/api/v1/customers/").status_code == 403


def test_crm_scoped_to_api_key_tenant(client, acme, brightbuild, acme_key):
    resp = client.get("/api/v1/customers/", HTTP_AUTHORIZATION=f"Api-Key {acme_key}")
    assert resp.status_code == 200
    emails = {c["email"] for c in resp.json()}
    assert emails == {"dana@example.com"}  # brightbuild's customer not present


def test_invalid_api_key_rejected(client, acme):
    resp = client.get("/api/v1/customers/", HTTP_AUTHORIZATION="Api-Key nonsense")
    assert resp.status_code == 403


def test_analytics_endpoint(client, acme, acme_key):
    resp = client.get("/api/v1/analytics/support", HTTP_AUTHORIZATION=f"Api-Key {acme_key}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["tenant"] == "acme"
    assert body["metrics"]["pipeline_value"] == 18500.0


def test_agent_endpoint_requires_known_tenant(client):
    resp = client.post(
        "/api/v1/agent/chat",
        data=json.dumps({"message": "hi"}),
        content_type="application/json",
        HTTP_X_TENANT="ghost",
    )
    assert resp.status_code == 400


def test_agent_endpoint_happy_path(api, acme):
    resp = api("What's the status of JOB-1042?", "acme")
    assert resp.status_code == 200
    data = resp.json()
    assert "JOB-1042" in data["reply"]
    assert data["conversation_id"]


def test_healthz(client):
    assert client.get("/healthz").json()["status"] == "ok"

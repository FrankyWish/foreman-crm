# Foreman — multi-tenant CRM with an AI support agent

A production-shaped **Django + DRF** backend for a multi-tenant, home-improvement
CRM, with an **LLM support agent** that answers customer questions and takes real
actions (look up a job, search the help centre, open a ticket, escalate to a
human) — every action strictly scoped to the calling tenant.

Built to mirror a real SaaS stack: **Python/Django · PostgreSQL · AWS-ready ·
AI agents/automation**.

> **Runs with zero setup.** No API key and no Postgres required: it defaults to
> SQLite and a deterministic offline agent, so `migrate → seed → runserver` just
> works. Add `ANTHROPIC_API_KEY` to switch on the live Claude tool-use loop, and
> set `DATABASE_URL` to run on Postgres/RDS — no code changes.

---

## Why this design

The two decisions worth reading the code for:

**1. Isolation that fails closed.** Every tenant-owned table carries a `tenant`
FK, and the default ORM manager auto-filters to the active tenant resolved per
request. If no tenant is in context, queries return *nothing* rather than
everything — a missing scope can never leak another company's data. The whole
guarantee lives in [`tenants/managers.py`](tenants/managers.py) and is covered by
[dedicated tests](tests/test_tenant_isolation.py).

**2. The agent can't out-reach its tenant.** The model calls tools, but every
tool runs through those same scoped managers. So even if the model is tricked
into asking for another tenant's job, the data layer returns "not found." This is
enforced by construction, not by trusting the prompt — see
[`test_agent_cannot_read_other_tenants_job`](tests/test_agent.py).

---

## Quickstart

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt

python manage.py migrate
python manage.py seed_demo        # two demo tenants + data; prints API keys
python manage.py runserver
```

Open <http://localhost:8000> for the **support-widget demo**. Try:

- *"What's the status of JOB-1042?"* → agent calls `get_project_status`
- *"How long is the cabinet warranty?"* → agent searches the knowledge base
- *"My install was damaged, please help"* → agent opens a ticket
- Switch the tenant dropdown to **BrightBuild** and ask about `JOB-1042` again —
  it can't be found. That's the isolation boundary, live.

Or with Docker + Postgres:

```bash
docker compose up --build      # migrates, seeds, serves on :8000
```

---

## The AI support agent

```
customer message
      │
      ▼
 run_agent ──►  LLM (Claude tool-use loop, or scripted offline client)
      ▲                   │ requests a tool
      │  tool result      ▼
      └──────────  dispatch(tool)  ──►  ORM (tenant-scoped)
```

| Tool | What it does |
|------|--------------|
| `search_knowledge_base` | Relevance-ranked retrieval over the tenant's help articles (RAG) |
| `lookup_customer` / `list_customer_projects` | Find a customer and their jobs |
| `get_project_status` | Status & schedule of a job by reference |
| `create_support_ticket` | Opens a ticket flagged `opened_by_agent` |
| `escalate_to_human` | Flags the conversation and opens a high-priority ticket |

The LLM is swapped behind one interface
([`agent/llm/base.py`](agent/llm/base.py)): `AnthropicClient` runs the live
tool-use loop; `ScriptedClient` is a deterministic stand-in so the app, the demo,
and the test suite all run offline. The factory picks one based on whether
`ANTHROPIC_API_KEY` is set. Every message, tool call, and reply is persisted for
a full audit trail.

---

## API

The CRM data API uses tenant-scoped API keys (`Authorization: Api-Key …`,
printed by `seed_demo`). The support-widget endpoint is public but resolved by
tenant (`X-Tenant` header or sub-domain), exactly like an embeddable web widget.

```bash
KEY=fk_acme_...    # from seed_demo output

# Tenant-scoped CRM data
curl -H "Authorization: Api-Key $KEY" localhost:8000/api/v1/customers/
curl -H "Authorization: Api-Key $KEY" localhost:8000/api/v1/projects/

# Operational dashboard (raw-SQL: CTEs + conditional aggregation)
curl -H "Authorization: Api-Key $KEY" localhost:8000/api/v1/analytics/support

# Support agent (public widget endpoint)
curl -X POST localhost:8000/api/v1/agent/chat \
  -H "Content-Type: application/json" -H "X-Tenant: acme" \
  -d '{"message":"status of JOB-1042?"}'
```

| Method | Path | Auth |
|--------|------|------|
| `GET/POST` | `/api/v1/{customers,projects,tickets,knowledge}/` | API key |
| `GET` | `/api/v1/analytics/support` | API key |
| `POST` | `/api/v1/agent/chat` | tenant header (public widget) |
| `GET` | `/healthz` | none (load-balancer probe) |

See [`docs/API.md`](docs/API.md) for full request/response shapes.

---

## SQL

Beyond the ORM, the analytics endpoint
([`crm/views.py`](crm/views.py)) runs a single parameterised query using CTEs,
`COUNT(... ) FILTER (WHERE ...)` conditional aggregation, and a tenant-scoped
`WHERE` clause to compute ticket and pipeline metrics in one round-trip. Schema
constraints and composite indexes (`uniq_project_reference_per_tenant`,
`(tenant, status)`, …) live on the [models](crm/models.py).

---

## Testing & CI

```bash
pytest -q --cov=.        # 19 tests, ~85% coverage
ruff check .             # lint
```

The suite focuses on the things that matter for a SaaS: tenant isolation
(including fail-closed behaviour and the auto-stamp on create), agent tool
selection and cross-tenant safety, and API auth/scoping. GitHub Actions runs
lint + tests, checks migrations are complete, and builds the Docker image on
every push ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)).

---

## Deploying on AWS

Twelve-factor config means the same image runs anywhere; only env vars change.

- **Compute:** the [`Dockerfile`](Dockerfile) is a multi-stage build serving via
  gunicorn behind WhiteNoise, with a `/healthz` HEALTHCHECK — drop into ECS
  Fargate or Elastic Beanstalk behind an ALB.
- **Database:** set `DATABASE_URL` to your RDS Postgres instance.
- **Static/media:** static is served by WhiteNoise; set `USE_S3=true` +
  `AWS_STORAGE_BUCKET_NAME` to store uploads on S3 (django-storages).
- **Secrets:** inject `DJANGO_SECRET_KEY` and `ANTHROPIC_API_KEY` from SSM /
  Secrets Manager. Security hardening (HSTS, secure cookies, SSL redirect) turns
  on automatically when `DJANGO_DEBUG=false`.

More detail in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

---

## Layout

```
config/      settings, urls, wsgi/asgi
core/        shared base models, health check, demo view
tenants/     Tenant model, context var, scoped manager, resolver middleware
accounts/    custom user, hashed API keys, API-key auth
crm/         Customer / Project / Ticket / KnowledgeArticle, REST API, analytics
agent/       conversation models, tools, LLM clients, the runner
tests/       isolation / agent / API tests
```

## License

MIT — see [LICENSE](LICENSE).

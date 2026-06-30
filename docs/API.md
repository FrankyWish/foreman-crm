# API reference

Base URL: `/api/v1`

## Authentication

- **CRM data endpoints** require a tenant API key:
  `Authorization: Api-Key fk_<tenant>_<secret>` (printed by `seed_demo`).
- **The agent endpoint** is a public support widget, scoped by the `X-Tenant`
  header (or sub-domain). No user login — end customers aren't CRM users.

## Agent

### `POST /agent/chat`

Request:

```json
{
  "message": "What's the status of JOB-1042?",
  "conversation_id": null,
  "customer_email": "dana@example.com"
}
```

Response:

```json
{
  "conversation_id": 1,
  "reply": "Job JOB-1042 (Master bathroom remodel) for Dana Whitfield is currently 'In progress'. It's scheduled for 2026-07-05.",
  "tool_calls": [
    {"tool": "get_project_status", "input": {"reference": "JOB-1042"}, "result": {"found": true, "project": {"...": "..."}}}
  ],
  "escalated": false
}
```

Pass the returned `conversation_id` back on the next message to continue the
thread. `tool_calls` is the audit of what the agent did this turn.

Errors: `400` unknown tenant or invalid body · `404` conversation not found ·
`429` rate limited.

## CRM resources

Standard REST collections, all auto-scoped to the key's tenant:

| Method | Path |
|--------|------|
| `GET`, `POST` | `/customers/`, `/projects/`, `/tickets/`, `/knowledge/` |
| `GET`, `PUT`, `PATCH`, `DELETE` | `/{resource}/{id}/` |

Example create:

```bash
curl -X POST localhost:8000/api/v1/customers/ \
  -H "Authorization: Api-Key $KEY" -H "Content-Type: application/json" \
  -d '{"name":"New Customer","email":"new@example.com"}'
```

## Analytics

### `GET /analytics/support`

Returns tenant ticket and pipeline metrics computed in a single raw-SQL query:

```json
{
  "tenant": "acme",
  "metrics": {
    "total_tickets": 2, "open_tickets": 1,
    "agent_opened_tickets": 1, "urgent_tickets": 0,
    "pipeline_value": 40000.0
  },
  "by_status": [{"status": "in_progress", "jobs": 1, "value": 18500.0}]
}
```

## Health

### `GET /healthz`

`{"status": "ok"}` when the app and database are reachable; `503` otherwise.

# Architecture

## Request lifecycle

```mermaid
flowchart TD
    A[Incoming request] --> B[TenantResolverMiddleware]
    B -->|X-Tenant / subdomain| C{Tenant found?}
    C -->|no| D[request.tenant = None]
    C -->|yes| E[bind tenant to ContextVar]
    E --> F[View / DRF]
    D --> F
    F -->|API key path| G[ApiKeyAuthentication binds tenant]
    F --> H[ORM via TenantScopedManager]
    H --> I[(Database — rows filtered by tenant_id)]
    F --> J[process_response unwinds token stack]
```

The active tenant is held in a `ContextVar` (`tenants/context.py`), which is
coroutine- and thread-safe. Both the middleware and the API-key authenticator
push their reset token onto `request._tenant_tokens`; the middleware unwinds the
whole stack on the way out, so a tenant can never leak into the next request on a
reused worker thread. (A missing reset here was a real bug the tests caught.)

## Multi-tenancy: row-level, shared schema

Every tenant-owned model inherits `TenantOwnedModel`, which adds a `tenant` FK and
two managers:

- `objects` — `TenantScopedManager`, auto-filters to the active tenant and
  **fails closed** (returns nothing when no tenant is set).
- `all_tenants` — explicit, unscoped, for admin/ops and cross-tenant analytics.

On create, the active tenant is stamped automatically; saving with no tenant in
context raises rather than writing an orphan row.

**Why shared-schema over schema-per-tenant:** single-pass migrations, simple
connection pooling, and trivial cross-tenant analytics — the right fit for a lean
team on one RDS instance. The isolation guarantee is centralised in one file and
covered by tests, which is what makes the trade-off safe. The natural upgrade path
if a tenant needs hard isolation is to move that tenant to its own database via
Django's database router, with no change to application code.

## The agent

```mermaid
sequenceDiagram
    participant C as Customer
    participant R as run_agent
    participant L as LLM client
    participant T as Tools (tenant-scoped)
    C->>R: message
    R->>L: messages + tool schemas
    L-->>R: tool_use(get_project_status)
    R->>T: dispatch (within tenant scope)
    T-->>R: result JSON
    R->>L: tool_result
    L-->>R: final text answer
    R-->>C: reply + audit of tool calls
```

`run_agent` drives a bounded tool-use loop (`AGENT_MAX_TOOL_TURNS`). The
`LLMClient` protocol has two implementations — live Claude and a deterministic
scripted client — so behaviour is identical with or without an API key. Tools
return plain JSON and execute through the scoped managers, so the agent inherits
tenant isolation for free.

## Data model

```mermaid
erDiagram
    Tenant ||--o{ Customer : has
    Tenant ||--o{ Project : has
    Tenant ||--o{ Ticket : has
    Tenant ||--o{ KnowledgeArticle : has
    Tenant ||--o{ Conversation : has
    Customer ||--o{ Project : owns
    Customer ||--o{ Ticket : raises
    Conversation ||--o{ Message : contains
    Project ||--o{ Ticket : about
```

## Trade-offs and next steps

- **Knowledge retrieval** is keyword relevance ranking today (no external
  dependency). The production upgrade is pgvector embeddings behind the same
  `search_knowledge_base` tool — the interface doesn't change.
- **Throttling** uses DRF's scoped rate limit on the agent endpoint; a real
  deployment would move this to the edge (API gateway / WAF).
- **Async** — the context layer is ContextVar-based specifically so the runner
  can move to async views and streaming responses without a rewrite.

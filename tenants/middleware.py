"""
Resolve the active tenant for each request and bind it to the context.

Resolution order (first match wins):
  1. ``X-Tenant`` HTTP header        -> API clients & the demo UI
  2. Sub-domain                      -> acme.app.closetcrm.com  => slug "acme"
  3. ``?tenant=`` query parameter    -> local development convenience

API-key authentication may bind a tenant later (see accounts.auth) — the key is
always authoritative for programmatic calls. Both paths push their reset token
onto ``request._tenant_tokens``; this middleware unwinds the whole stack on the
way out so the ContextVar can never leak into the next request on a pooled
worker thread.
"""
from __future__ import annotations

from django.utils.deprecation import MiddlewareMixin

from tenants.context import reset_current_tenant, set_current_tenant
from tenants.models import Tenant

PUBLIC_PATHS = ("/healthz", "/admin", "/static")


def bind_tenant(request, tenant) -> None:
    """Bind a tenant to the request context and register it for cleanup."""
    request.tenant = tenant
    request._tenant_tokens.append(set_current_tenant(tenant))


def _resolve_slug(request) -> str | None:
    header = request.headers.get("X-Tenant")
    if header:
        return header.strip().lower()

    host = request.get_host().split(":")[0]
    parts = host.split(".")
    if len(parts) > 2 and parts[0] not in {"www", "app", "api"}:
        return parts[0].lower()

    qp = request.GET.get("tenant")
    return qp.strip().lower() if qp else None


class TenantResolverMiddleware(MiddlewareMixin):
    def process_request(self, request):
        request.tenant = None
        request._tenant_tokens = []
        if request.path.startswith(PUBLIC_PATHS):
            return None

        slug = _resolve_slug(request)
        if not slug:
            return None
        tenant = Tenant.objects.filter(slug=slug, is_active=True).first()
        if tenant:
            bind_tenant(request, tenant)
        return None

    def process_response(self, request, response):
        for token in reversed(getattr(request, "_tenant_tokens", [])):
            reset_current_tenant(token)
        request._tenant_tokens = []
        return response

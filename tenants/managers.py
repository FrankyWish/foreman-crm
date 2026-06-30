"""
Row-level multi-tenancy.

Every tenant-owned table carries a ``tenant`` FK. ``TenantScopedManager``
transparently filters reads to the active tenant and stamps the tenant on
creates, so application code never has to remember to add ``.filter(tenant=...)``
— forgetting that filter is the classic SaaS data-leak bug, and here it is
impossible by construction.

Why row-level (shared schema) over schema-per-tenant: it keeps migrations
single-pass, connection-pooling simple, and cross-tenant analytics trivial,
which matches a lean team running on one RDS instance. The isolation guarantee
is enforced in one place (this file) and covered by tests.
"""
from __future__ import annotations

from django.core.exceptions import ImproperlyConfigured
from django.db import models

from core.models import TimeStampedModel
from tenants.context import get_current_tenant


class TenantQuerySet(models.QuerySet):
    def for_tenant(self, tenant) -> TenantQuerySet:
        return self.filter(tenant=tenant)


class TenantScopedManager(models.Manager.from_queryset(TenantQuerySet)):
    """Default manager that auto-filters to the active tenant."""

    def get_queryset(self) -> TenantQuerySet:
        qs = super().get_queryset()
        tenant = get_current_tenant()
        if tenant is None:
            # No tenant in context => return nothing rather than everything.
            # Fail closed: a missing scope must never leak all tenants' rows.
            return qs.none()
        return qs.filter(tenant=tenant)


class AllTenantsManager(models.Manager.from_queryset(TenantQuerySet)):
    """Escape hatch for admin/ops/cross-tenant analytics. Use deliberately."""


class TenantOwnedModel(TimeStampedModel):
    """Abstract base for everything that belongs to exactly one tenant."""

    tenant = models.ForeignKey(
        "tenants.Tenant", on_delete=models.CASCADE, related_name="%(class)ss"
    )

    objects = TenantScopedManager()  # tenant-safe (default)
    all_tenants = AllTenantsManager()  # explicit, unscoped

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        # Stamp the active tenant on first save if not already set.
        if self.tenant_id is None:
            tenant = get_current_tenant()
            if tenant is None:
                raise ImproperlyConfigured(
                    f"Cannot save {type(self).__name__} without an active tenant. "
                    "Wrap the call in tenants.context.use_tenant(...)."
                )
            self.tenant = tenant
        super().save(*args, **kwargs)

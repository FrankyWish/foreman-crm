"""
Active-tenant context.

A ``ContextVar`` holds the tenant for the current request/task. Middleware sets
it; the scoped ORM managers read it. ContextVars are coroutine- and thread-safe,
so this is correct under both WSGI threads and ASGI async views — unlike a bare
module global or thread-local.
"""
from __future__ import annotations

import contextlib
from collections.abc import Iterator
from contextvars import ContextVar
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # avoid import cycle at runtime
    from tenants.models import Tenant

_current_tenant: ContextVar[Tenant | None] = ContextVar("current_tenant", default=None)


def set_current_tenant(tenant: Tenant | None):
    """Bind a tenant to the current context. Returns a reset token."""
    return _current_tenant.set(tenant)


def get_current_tenant() -> Tenant | None:
    return _current_tenant.get()


def reset_current_tenant(token) -> None:
    _current_tenant.reset(token)


@contextlib.contextmanager
def use_tenant(tenant: Tenant | None) -> Iterator[None]:
    """
    Scope a block of code to a tenant. Handy in management commands, Celery
    tasks, and tests::

        with use_tenant(acme):
            Customer.objects.create(name="...")
    """
    token = set_current_tenant(tenant)
    try:
        yield
    finally:
        reset_current_tenant(token)

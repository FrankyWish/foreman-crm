from __future__ import annotations

import hashlib
import secrets

from django.contrib.auth.models import AbstractUser
from django.db import models

from core.models import TimeStampedModel


class User(AbstractUser):
    """
    Custom user. ``tenant`` is null for platform staff/superusers (who operate
    across tenants) and set for ordinary company members.
    """

    tenant = models.ForeignKey(
        "tenants.Tenant",
        on_delete=models.CASCADE,
        related_name="users",
        null=True,
        blank=True,
    )

    def __str__(self) -> str:
        scope = self.tenant.slug if self.tenant_id else "platform"
        return f"{self.username} [{scope}]"


def _hash_key(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


class ApiKey(TimeStampedModel):
    """
    Programmatic credential scoped to one tenant. Only the SHA-256 hash is
    stored; the plaintext is shown exactly once at creation time.
    """

    tenant = models.ForeignKey(
        "tenants.Tenant", on_delete=models.CASCADE, related_name="api_keys"
    )
    name = models.CharField(max_length=120)
    prefix = models.CharField(max_length=12, db_index=True)
    hashed_key = models.CharField(max_length=64, unique=True)
    is_active = models.BooleanField(default=True)
    last_used_at = models.DateTimeField(null=True, blank=True)

    @classmethod
    def generate(cls, tenant, name: str) -> tuple[ApiKey, str]:
        raw = f"fk_{tenant.slug}_{secrets.token_urlsafe(32)}"
        obj = cls.objects.create(
            tenant=tenant,
            name=name,
            prefix=raw[:12],
            hashed_key=_hash_key(raw),
        )
        return obj, raw

    @classmethod
    def resolve(cls, raw: str) -> ApiKey | None:
        return cls.objects.filter(hashed_key=_hash_key(raw), is_active=True).first()

    def __str__(self) -> str:
        return f"{self.name} ({self.prefix}…)"

from __future__ import annotations

from django.db import models

from core.models import TimeStampedModel


class Tenant(TimeStampedModel):
    """A ClosetCRM customer company (e.g. a home-improvement contractor)."""

    PLAN_CHOICES = [
        ("starter", "Starter"),
        ("pro", "Pro"),
        ("enterprise", "Enterprise"),
    ]

    name = models.CharField(max_length=200)
    slug = models.SlugField(
        max_length=63, unique=True, help_text="Subdomain / URL handle, e.g. 'acme'."
    )
    plan = models.CharField(max_length=20, choices=PLAN_CHOICES, default="starter")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.slug})"

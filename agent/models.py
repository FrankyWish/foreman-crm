from __future__ import annotations

from django.db import models

from tenants.managers import TenantOwnedModel


class Conversation(TenantOwnedModel):
    """A single support chat session for one end customer."""

    customer = models.ForeignKey(
        "crm.Customer", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="conversations",
    )
    external_ref = models.CharField(
        max_length=120, blank=True, help_text="Caller-supplied session id (e.g. web widget)."
    )
    is_escalated = models.BooleanField(default=False)

    def __str__(self) -> str:
        return f"Conversation #{self.pk}"


class Message(TenantOwnedModel):
    class Role(models.TextChoices):
        USER = "user", "User"
        ASSISTANT = "assistant", "Assistant"
        TOOL = "tool", "Tool"

    conversation = models.ForeignKey(
        Conversation, on_delete=models.CASCADE, related_name="messages"
    )
    role = models.CharField(max_length=20, choices=Role.choices)
    content = models.TextField(blank=True)
    # Audit trail of which tools the agent invoked on this turn.
    tool_calls = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.role}: {self.content[:40]}"

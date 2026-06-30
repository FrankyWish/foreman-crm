from __future__ import annotations

from django.db import models

from tenants.managers import TenantOwnedModel


class Customer(TenantOwnedModel):
    name = models.CharField(max_length=200)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=40, blank=True)
    address = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "email"],
                condition=~models.Q(email=""),
                name="uniq_customer_email_per_tenant",
            )
        ]
        indexes = [models.Index(fields=["tenant", "name"])]

    def __str__(self) -> str:
        return self.name


class Project(TenantOwnedModel):
    """A home-improvement job for a customer."""

    class Status(models.TextChoices):
        LEAD = "lead", "Lead"
        SCHEDULED = "scheduled", "Scheduled"
        IN_PROGRESS = "in_progress", "In progress"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    class Category(models.TextChoices):
        KITCHEN = "kitchen", "Kitchen"
        BATH = "bath", "Bathroom"
        CLOSET = "closet", "Closet / storage"
        ROOFING = "roofing", "Roofing"
        FLOORING = "flooring", "Flooring"
        OTHER = "other", "Other"

    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="projects")
    reference = models.CharField(max_length=20, help_text="Human-friendly job code, e.g. JOB-1042.")
    title = models.CharField(max_length=200)
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.OTHER)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.LEAD, db_index=True
    )
    estimated_value = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    scheduled_for = models.DateField(null=True, blank=True)
    completed_on = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "reference"], name="uniq_project_reference_per_tenant"
            )
        ]
        indexes = [models.Index(fields=["tenant", "status"])]

    def __str__(self) -> str:
        return f"{self.reference} · {self.title}"


class Ticket(TenantOwnedModel):
    """A customer support request. Can be opened by a human or by the agent."""

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        PENDING = "pending", "Pending"
        RESOLVED = "resolved", "Resolved"
        CLOSED = "closed", "Closed"

    class Priority(models.TextChoices):
        LOW = "low", "Low"
        NORMAL = "normal", "Normal"
        HIGH = "high", "High"
        URGENT = "urgent", "Urgent"

    customer = models.ForeignKey(
        Customer, on_delete=models.SET_NULL, null=True, blank=True, related_name="tickets"
    )
    project = models.ForeignKey(
        Project, on_delete=models.SET_NULL, null=True, blank=True, related_name="tickets"
    )
    subject = models.CharField(max_length=200)
    body = models.TextField(blank=True)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.OPEN, db_index=True
    )
    priority = models.CharField(max_length=20, choices=Priority.choices, default=Priority.NORMAL)
    opened_by_agent = models.BooleanField(default=False)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["tenant", "status", "priority"])]

    def __str__(self) -> str:
        return f"#{self.pk} {self.subject}"


class KnowledgeArticle(TenantOwnedModel):
    """A help-center article the support agent searches to answer questions."""

    title = models.CharField(max_length=200)
    body = models.TextField()
    tags = models.CharField(max_length=300, blank=True, help_text="Comma-separated.")
    is_published = models.BooleanField(default=True)

    class Meta:
        ordering = ["title"]
        indexes = [models.Index(fields=["tenant", "is_published"])]

    def __str__(self) -> str:
        return self.title

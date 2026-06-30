from __future__ import annotations

from rest_framework import serializers

from crm.models import Customer, KnowledgeArticle, Project, Ticket


class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = ["id", "name", "email", "phone", "address", "created_at"]
        read_only_fields = ["id", "created_at"]


class ProjectSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source="customer.name", read_only=True)

    class Meta:
        model = Project
        fields = [
            "id", "reference", "title", "category", "status", "estimated_value",
            "scheduled_for", "completed_on", "customer", "customer_name", "created_at",
        ]
        read_only_fields = ["id", "created_at", "customer_name"]


class TicketSerializer(serializers.ModelSerializer):
    class Meta:
        model = Ticket
        fields = [
            "id", "subject", "body", "status", "priority", "customer", "project",
            "opened_by_agent", "resolved_at", "created_at",
        ]
        read_only_fields = ["id", "opened_by_agent", "created_at"]


class KnowledgeArticleSerializer(serializers.ModelSerializer):
    class Meta:
        model = KnowledgeArticle
        fields = ["id", "title", "body", "tags", "is_published", "created_at"]
        read_only_fields = ["id", "created_at"]

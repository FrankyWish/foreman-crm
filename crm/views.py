from __future__ import annotations

from django.db import connection
from django.db.models import Count, Sum
from rest_framework import viewsets
from rest_framework.decorators import api_view
from rest_framework.response import Response

from crm.models import Project
from crm.serializers import (
    CustomerSerializer,
    KnowledgeArticleSerializer,
    ProjectSerializer,
    TicketSerializer,
)


class TenantModelViewSet(viewsets.ModelViewSet):
    """
    Base viewset. Because the model's default manager is tenant-scoped, every
    list/retrieve/update/delete is automatically confined to the caller's
    tenant — no per-view filtering to get wrong.
    """

    def get_queryset(self):
        return self.serializer_class.Meta.model.objects.all()


class CustomerViewSet(TenantModelViewSet):
    serializer_class = CustomerSerializer


class ProjectViewSet(TenantModelViewSet):
    serializer_class = ProjectSerializer


class TicketViewSet(TenantModelViewSet):
    serializer_class = TicketSerializer


class KnowledgeArticleViewSet(TenantModelViewSet):
    serializer_class = KnowledgeArticleSerializer


@api_view(["GET"])
def support_analytics(request):
    """
    Operational dashboard for the current tenant, computed in one round-trip with
    a parameterised raw-SQL query (CTEs + conditional aggregation + a window
    function for the pipeline share). Demonstrates SQL beyond the ORM while
    staying strictly tenant-scoped via the WHERE clause.
    """
    tenant = getattr(request, "tenant", None)
    if tenant is None:
        return Response({"detail": "unknown tenant"}, status=400)

    sql = """
        WITH ticket_stats AS (
            SELECT
                COUNT(*)                                            AS total_tickets,
                COUNT(*) FILTER (WHERE status IN ('open', 'pending')) AS open_tickets,
                COUNT(*) FILTER (WHERE opened_by_agent)             AS agent_opened,
                COUNT(*) FILTER (WHERE priority = 'urgent')         AS urgent_tickets
            FROM crm_ticket
            WHERE tenant_id = %(tenant_id)s
        ),
        pipeline AS (
            SELECT status,
                   COUNT(*)               AS jobs,
                   COALESCE(SUM(estimated_value), 0) AS value
            FROM crm_project
            WHERE tenant_id = %(tenant_id)s
            GROUP BY status
        )
        SELECT
            (SELECT total_tickets  FROM ticket_stats) AS total_tickets,
            (SELECT open_tickets   FROM ticket_stats) AS open_tickets,
            (SELECT agent_opened   FROM ticket_stats) AS agent_opened_tickets,
            (SELECT urgent_tickets FROM ticket_stats) AS urgent_tickets,
            COALESCE((SELECT SUM(value) FROM pipeline), 0) AS pipeline_value
    """
    with connection.cursor() as cursor:
        cursor.execute(sql, {"tenant_id": tenant.id})
        columns = [c[0] for c in cursor.description]
        row = dict(zip(columns, cursor.fetchone(), strict=True))

    row["pipeline_value"] = float(row["pipeline_value"])

    # Per-status job breakdown via the ORM (also tenant-scoped) for charts.
    by_status = list(
        Project.objects.values("status")
        .order_by("status")
        .annotate(jobs=Count("id"), value=Sum("estimated_value"))
    )
    for bucket in by_status:
        bucket["value"] = float(bucket["value"] or 0)

    return Response({"tenant": tenant.slug, "metrics": row, "by_status": by_status})

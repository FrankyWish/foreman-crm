from django.urls import include, path
from rest_framework.routers import DefaultRouter

from crm.views import (
    CustomerViewSet,
    KnowledgeArticleViewSet,
    ProjectViewSet,
    TicketViewSet,
    support_analytics,
)

router = DefaultRouter()
router.register("customers", CustomerViewSet, basename="customer")
router.register("projects", ProjectViewSet, basename="project")
router.register("tickets", TicketViewSet, basename="ticket")
router.register("knowledge", KnowledgeArticleViewSet, basename="knowledge")

urlpatterns = [
    path("analytics/support", support_analytics, name="support-analytics"),
    path("", include(router.urls)),
]

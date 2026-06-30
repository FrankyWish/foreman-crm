from django.contrib import admin
from django.urls import include, path

from core.views import demo_page, healthz

urlpatterns = [
    path("", demo_page, name="demo"),
    path("healthz", healthz, name="healthz"),
    path("admin/", admin.site.urls),
    path("api/v1/", include("crm.urls")),
    path("api/v1/agent/", include("agent.urls")),
]

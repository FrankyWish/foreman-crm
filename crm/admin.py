from django.contrib import admin

from crm.models import Customer, KnowledgeArticle, Project, Ticket


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ("name", "email", "tenant", "created_at")
    list_filter = ("tenant",)
    search_fields = ("name", "email")
    # Show every tenant's rows in admin (ops view), not just the active one.
    def get_queryset(self, request):
        return Customer.all_tenants.all()


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ("reference", "title", "status", "category", "tenant")
    list_filter = ("tenant", "status", "category")
    search_fields = ("reference", "title")

    def get_queryset(self, request):
        return Project.all_tenants.all()


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = ("subject", "status", "priority", "opened_by_agent", "tenant")
    list_filter = ("tenant", "status", "priority", "opened_by_agent")

    def get_queryset(self, request):
        return Ticket.all_tenants.all()


@admin.register(KnowledgeArticle)
class KnowledgeArticleAdmin(admin.ModelAdmin):
    list_display = ("title", "is_published", "tenant")
    list_filter = ("tenant", "is_published")
    search_fields = ("title", "body")

    def get_queryset(self, request):
        return KnowledgeArticle.all_tenants.all()

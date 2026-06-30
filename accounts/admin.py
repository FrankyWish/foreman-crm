from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from accounts.models import ApiKey, User

admin.site.register(User, UserAdmin)


@admin.register(ApiKey)
class ApiKeyAdmin(admin.ModelAdmin):
    list_display = ("name", "tenant", "prefix", "is_active", "last_used_at")
    list_filter = ("is_active", "tenant")
    readonly_fields = ("prefix", "hashed_key", "last_used_at")

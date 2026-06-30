from django.contrib import admin

from agent.models import Conversation, Message


class MessageInline(admin.TabularInline):
    model = Message
    extra = 0
    readonly_fields = ("role", "content", "tool_calls", "created_at")

    def get_queryset(self, request):
        return Message.all_tenants.all()


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ("id", "tenant", "customer", "is_escalated", "created_at")
    list_filter = ("tenant", "is_escalated")
    inlines = [MessageInline]

    def get_queryset(self, request):
        return Conversation.all_tenants.all()

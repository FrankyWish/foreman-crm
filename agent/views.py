from __future__ import annotations

from rest_framework import serializers, status, throttling
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
    throttle_classes,
)
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from agent.models import Conversation
from agent.runner import run_agent
from crm.models import Customer


class ChatRequestSerializer(serializers.Serializer):
    message = serializers.CharField(max_length=4000)
    conversation_id = serializers.IntegerField(required=False, allow_null=True)
    external_ref = serializers.CharField(
        required=False, allow_blank=True, allow_null=True, max_length=120
    )
    customer_email = serializers.EmailField(required=False, allow_blank=True, allow_null=True)


class AgentBurstThrottle(throttling.ScopedRateThrottle):
    scope = "agent"


@api_view(["POST"])
@authentication_classes([])  # public support widget — scoped by tenant, not user
@permission_classes([AllowAny])
@throttle_classes([AgentBurstThrottle])
def chat(request):
    """
    Public support-widget endpoint. The tenant is resolved from the request
    (``X-Tenant`` header or sub-domain), so a widget embedded on tenant A's site
    can only ever touch tenant A's data.
    """
    tenant = getattr(request, "tenant", None)
    if tenant is None:
        return Response(
            {"detail": "Unknown tenant. Send an X-Tenant header or use a tenant sub-domain."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    payload = ChatRequestSerializer(data=request.data)
    payload.is_valid(raise_exception=True)
    data = payload.validated_data

    conversation = None
    if data.get("conversation_id"):
        # Scoped manager guarantees this can only resolve within the tenant.
        conversation = Conversation.objects.filter(pk=data["conversation_id"]).first()
        if conversation is None:
            return Response(
                {"detail": "conversation not found"}, status=status.HTTP_404_NOT_FOUND
            )
    if conversation is None:
        conversation = Conversation.objects.create(external_ref=data.get("external_ref", ""))

    customer = None
    if data.get("customer_email"):
        customer = Customer.objects.filter(email__iexact=data["customer_email"]).first()

    reply = run_agent(message=data["message"], conversation=conversation, customer=customer)
    return Response(
        {
            "conversation_id": reply.conversation_id,
            "reply": reply.text,
            "tool_calls": reply.tool_calls,
            "escalated": reply.escalated,
        }
    )

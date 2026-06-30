"""
``Authorization: Api-Key fk_<tenant>_<secret>`` authentication.

The key is authoritative for the tenant on programmatic calls: a successful
auth binds the active tenant to the key's tenant, so the request can only ever
touch that tenant's data regardless of any header the caller sent.
"""
from __future__ import annotations

from django.utils import timezone
from rest_framework import authentication, exceptions

from accounts.models import ApiKey, User


class ApiKeyAuthentication(authentication.BaseAuthentication):
    keyword = "Api-Key"

    def authenticate(self, request):
        header = authentication.get_authorization_header(request).decode()
        if not header.startswith(self.keyword):
            return None
        raw = header[len(self.keyword):].strip()
        if not raw:
            raise exceptions.AuthenticationFailed("Missing API key.")

        api_key = ApiKey.resolve(raw)
        if api_key is None:
            raise exceptions.AuthenticationFailed("Invalid or revoked API key.")

        api_key.last_used_at = timezone.now()
        api_key.save(update_fields=["last_used_at"])

        # The key decides the tenant — overrides any X-Tenant header. Register
        # the binding for cleanup so it can't leak past this request.
        from tenants.middleware import bind_tenant

        if not hasattr(request, "_tenant_tokens"):
            request._tenant_tokens = []
        bind_tenant(request, api_key.tenant)

        user = (
            User.objects.filter(tenant=api_key.tenant, is_active=True)
            .order_by("id")
            .first()
        )
        if user is None:
            # A service principal so DRF has an authenticated user object.
            user = User(username=f"svc:{api_key.prefix}", tenant=api_key.tenant)
        return (user, api_key)

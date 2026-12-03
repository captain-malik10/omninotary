from rest_framework.exceptions import PermissionDenied, ValidationError

from core import roles
from core.permissions import IsSameTenant, user_role


class TenantScopedViewSetMixin:
    """Filters every queryset by request.user.tenant and assigns tenant on create.

    - platform_admin: sees all tenants (may pass ?tenant=<id> to narrow; must supply tenant on create).
    - client: additionally restricted via `filter_for_client(qs)` — override per viewset
      (default: `client_lookup` path to the portal user, e.g. "client__portal_user").
    """

    tenant_field = "tenant"
    client_lookup = None  # e.g. "client__portal_user"

    def get_permissions(self):
        perms = super().get_permissions()
        return perms + [IsSameTenant()]

    def get_queryset(self):
        qs = super().get_queryset()
        if getattr(self, "swagger_fake_view", False):
            return qs.none()
        user = self.request.user
        role = user_role(user)
        if role is None:
            return qs.none()
        if role == roles.PLATFORM_ADMIN:
            tenant_param = self.request.query_params.get("tenant")
            return qs.filter(**{f"{self.tenant_field}_id": tenant_param}) if tenant_param else qs
        if not user.tenant_id:
            return qs.none()
        qs = qs.filter(**{f"{self.tenant_field}_id": user.tenant_id})
        if role == roles.CLIENT:
            qs = self.filter_for_client(qs)
        return qs

    def filter_for_client(self, qs):
        if self.client_lookup:
            return qs.filter(**{self.client_lookup: self.request.user})
        return qs.none()

    def get_tenant_for_create(self, serializer):
        user = self.request.user
        if user_role(user) == roles.PLATFORM_ADMIN:
            tenant = serializer.validated_data.get("tenant")
            if tenant is None:
                raise ValidationError({"tenant": "Platform administrators must specify a tenant."})
            return tenant
        if not user.tenant_id:
            raise PermissionDenied("User is not bound to a tenant.")
        return user.tenant

    def perform_create(self, serializer):
        serializer.save(**{self.tenant_field: self.get_tenant_for_create(serializer)})

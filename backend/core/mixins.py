from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated

from audit.services import log_event
from core import roles
from core.permissions import IsSameTenant, user_role


class TenantScopedViewSetMixin:
    """Filters every queryset by request.user.tenant and assigns tenant on create.

    - platform_admin: sees all tenants (may pass ?tenant=<id> to narrow; must pass ?tenant=<id> on create).
    - client: additionally restricted via `filter_for_client(qs)`
      (default: `client_lookup`, e.g. "client__portal_user").
    - `action_permissions = {"list": [IsStaff], "create": [HasAnyRole(...)], "*": [...]}` overrides
      permission_classes per action ("*" = default for unspecified actions).
    - create/update/destroy are audited as "<audit_prefix>.created|updated|deleted".
    """

    tenant_field = "tenant"
    client_lookup = None
    action_permissions: dict = {}
    audit_prefix = None

    # ---- permissions ----
    def get_permissions(self):
        classes = None
        if self.action_permissions:
            classes = self.action_permissions.get(self.action, self.action_permissions.get("*"))
        perms = [c() for c in classes] if classes is not None else super().get_permissions()
        return [IsAuthenticated()] + perms + [IsSameTenant()]

    # ---- queryset scoping ----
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

    # ---- tenant assignment ----
    def get_request_tenant(self):
        from accounts.models import Tenant

        user = self.request.user
        if user_role(user) == roles.PLATFORM_ADMIN:
            tenant_id = self.request.query_params.get("tenant")
            if not tenant_id:
                raise ValidationError({"tenant": "Platform administrators must pass ?tenant=<id> to write data."})
            try:
                return Tenant.objects.get(pk=tenant_id)
            except (Tenant.DoesNotExist, ValueError):
                raise ValidationError({"tenant": "Unknown tenant."})
        if not user.tenant_id:
            raise PermissionDenied("User is not bound to a tenant.")
        return user.tenant

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        if not getattr(self, "swagger_fake_view", False) and self.request.user.is_authenticated:
            try:
                ctx["tenant"] = self.get_request_tenant()
            except Exception:
                ctx["tenant"] = None
        return ctx

    def _audit_name(self, verb):
        prefix = self.audit_prefix or self.get_queryset().model._meta.model_name
        return f"{prefix}.{verb}"

    def perform_create(self, serializer):
        instance = serializer.save(**{self.tenant_field: self.get_request_tenant()})
        log_event(self.request, self._audit_name("created"), instance)
        return instance

    def perform_update(self, serializer):
        instance = serializer.save()
        log_event(
            self.request,
            self._audit_name("updated"),
            instance,
            metadata={"fields": sorted(serializer.validated_data.keys())},
        )
        return instance

    def perform_destroy(self, instance):
        log_event(self.request, self._audit_name("deleted"), instance)
        instance.delete()

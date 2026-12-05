"""Firm / platform administration endpoints: tenants, offices, users (staff & portal users), roles."""

from rest_framework import mixins, serializers, viewsets
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated

from audit.services import log_event
from core import roles
from core.mixins import TenantScopedViewSetMixin
from core.permissions import IsFirmAdmin, IsPlatformAdmin, IsStaff
from core.serializers import TenantModelSerializer

from .models import Office, Role, Tenant, User


class RoleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Role
        fields = ["code", "name", "description"]


class TenantSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tenant
        fields = ["id", "name", "slug", "plan", "is_active", "jurisdiction_settings", "created_at", "updated_at"]

    def validate_jurisdiction_settings(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("Must be an object.")
        days = value.get("identity_check_validity_days")
        if days is not None and (not isinstance(days, int) or days <= 0):
            raise serializers.ValidationError("identity_check_validity_days must be a positive integer.")
        return value


class OfficeSerializer(TenantModelSerializer):
    class Meta:
        model = Office
        fields = ["id", "tenant", "name", "address", "timezone", "is_active", "created_at", "updated_at"]

    def validate_timezone(self, value):
        from zoneinfo import ZoneInfo

        try:
            ZoneInfo(value)
        except Exception:
            raise serializers.ValidationError("Unknown IANA timezone.")
        return value


class UserAdminSerializer(TenantModelSerializer):
    role = serializers.PrimaryKeyRelatedField(queryset=Role.objects.exclude(code=roles.PLATFORM_ADMIN))

    class Meta:
        model = User
        fields = [
            "id",
            "tenant",
            "email",
            "full_name",
            "phone",
            "role",
            "office",
            "is_active",
            "last_login",
            "created_at",
        ]
        read_only_fields = ["email", "last_login"]


class RoleViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Role.objects.all()
    serializer_class = RoleSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = None


class TenantViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """platform_admin: all tenants (create, plans, activation). firm_admin: read + edit own jurisdiction settings."""

    serializer_class = TenantSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_permissions(self):
        if self.action == "create":
            return [IsPlatformAdmin()]
        return [IsFirmAdmin()]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Tenant.objects.none()
        if self.request.user.role_id == roles.PLATFORM_ADMIN:
            return Tenant.objects.all()
        return Tenant.objects.filter(pk=self.request.user.tenant_id)

    def perform_create(self, serializer):
        t = serializer.save()
        log_event(self.request, "tenant.created", t, tenant=t)

    def perform_update(self, serializer):
        if self.request.user.role_id != roles.PLATFORM_ADMIN:
            forbidden = {"plan", "is_active", "slug"} & set(serializer.validated_data)
            if forbidden:
                raise PermissionDenied(f"Only platform administrators can change: {', '.join(sorted(forbidden))}.")
        t = serializer.save()
        log_event(self.request, "tenant.updated", t, tenant=t, metadata={"fields": sorted(serializer.validated_data)})


class OfficeViewSet(TenantScopedViewSetMixin, viewsets.ModelViewSet):
    queryset = Office.objects.all()
    serializer_class = OfficeSerializer
    action_permissions = {"list": [IsStaff], "retrieve": [IsStaff], "*": [IsFirmAdmin]}
    search_fields = ["name", "address"]


class UserViewSet(
    TenantScopedViewSetMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Employees & portal users of the firm. New users join via invitation (/api/auth/invite)."""

    queryset = User.objects.select_related("role", "office")
    serializer_class = UserAdminSerializer
    http_method_names = ["get", "patch", "head", "options"]
    action_permissions = {"list": [IsStaff], "retrieve": [IsStaff], "*": [IsFirmAdmin]}
    filterset_fields = ["role", "office", "is_active"]
    search_fields = ["email", "full_name"]
    audit_prefix = "user"

    def perform_update(self, serializer):
        if serializer.instance.pk == self.request.user.pk and (
            "role" in serializer.validated_data or serializer.validated_data.get("is_active") is False
        ):
            raise ValidationError({"role": "You cannot change your own role or deactivate yourself."})
        super().perform_update(serializer)

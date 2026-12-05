from django.contrib.auth import authenticate, password_validation
from django.contrib.auth.tokens import default_token_generator
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from rest_framework import serializers

from core import roles

from .models import Invitation, Office, Role, Tenant, User


class TenantSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Tenant
        fields = ["id", "name", "slug", "plan", "jurisdiction_settings"]


class OfficeSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Office
        fields = ["id", "name", "address", "timezone"]


class UserProfileSerializer(serializers.ModelSerializer):
    role = serializers.CharField(source="role_id", read_only=True)
    role_name = serializers.CharField(source="role.name", read_only=True)
    tenant = TenantSummarySerializer(read_only=True)
    office = OfficeSummarySerializer(read_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "full_name",
            "phone",
            "role",
            "role_name",
            "tenant",
            "office",
            "is_active",
            "last_login",
            "created_at",
        ]
        read_only_fields = fields


class UpdateProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["full_name", "phone"]


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        user = authenticate(self.context.get("request"), email=attrs["email"].lower(), password=attrs["password"])
        if user is None or not user.is_active:
            raise serializers.ValidationError("Invalid email or password.", code="invalid_credentials")
        if user.tenant_id and not user.tenant.is_active:
            raise serializers.ValidationError("This firm account is disabled.", code="tenant_inactive")
        attrs["user"] = user
        return attrs


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()


class RegisterSerializer(serializers.Serializer):
    """Client self-registration bound to a tenant (firm) by slug."""

    tenant_slug = serializers.SlugField()
    email = serializers.EmailField()
    full_name = serializers.CharField(max_length=200)
    phone = serializers.CharField(max_length=32, required=False, allow_blank=True)
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_email(self, value):
        value = value.lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return value

    def validate(self, attrs):
        try:
            attrs["tenant"] = Tenant.objects.get(slug=attrs["tenant_slug"], is_active=True)
        except Tenant.DoesNotExist:
            raise serializers.ValidationError({"tenant_slug": "Unknown or inactive firm."})
        password_validation.validate_password(
            attrs["password"], User(email=attrs["email"], full_name=attrs["full_name"])
        )
        return attrs


class InvitationSerializer(serializers.ModelSerializer):
    role = serializers.PrimaryKeyRelatedField(queryset=Role.objects.all())
    office = serializers.PrimaryKeyRelatedField(queryset=Office.objects.all(), required=False, allow_null=True)

    class Meta:
        model = Invitation
        fields = ["id", "email", "role", "office", "expires_at", "accepted_at", "created_at"]
        read_only_fields = ["id", "expires_at", "accepted_at", "created_at"]

    def validate_email(self, value):
        value = value.lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return value

    def validate_role(self, value):
        if value.code not in roles.INVITABLE_ROLES:
            raise serializers.ValidationError("This role cannot be assigned by invitation.")
        return value

    def validate(self, attrs):
        tenant = self.context["tenant"]
        office = attrs.get("office")
        if office and office.tenant_id != tenant.id:
            raise serializers.ValidationError({"office": "Office does not belong to your firm."})
        return attrs


class AcceptInviteSerializer(serializers.Serializer):
    token = serializers.CharField()
    full_name = serializers.CharField(max_length=200)
    phone = serializers.CharField(max_length=32, required=False, allow_blank=True)
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        try:
            invitation = Invitation.objects.select_related("tenant", "role").get(token=attrs["token"])
        except Invitation.DoesNotExist:
            raise serializers.ValidationError({"token": "Invalid invitation token."})
        if not invitation.is_usable:
            raise serializers.ValidationError({"token": "Invitation has expired or was already used."})
        if User.objects.filter(email__iexact=invitation.email).exists():
            raise serializers.ValidationError({"token": "An account for this email already exists."})
        password_validation.validate_password(
            attrs["password"], User(email=invitation.email, full_name=attrs["full_name"])
        )
        attrs["invitation"] = invitation
        return attrs


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        try:
            user = User.objects.get(pk=force_str(urlsafe_base64_decode(attrs["uid"])))
        except (User.DoesNotExist, ValueError, TypeError, OverflowError):
            raise serializers.ValidationError({"uid": "Invalid reset link."})
        if not default_token_generator.check_token(user, attrs["token"]):
            raise serializers.ValidationError({"token": "Invalid or expired reset token."})
        password_validation.validate_password(attrs["new_password"], user)
        attrs["user"] = user
        return attrs

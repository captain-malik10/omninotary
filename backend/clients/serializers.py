from django.utils import timezone
from rest_framework import serializers

from core.serializers import TenantModelSerializer
from documents.models import Document

from .models import Client, ClientConsent, IdentityCheck


class ClientConsentSerializer(TenantModelSerializer):
    class Meta:
        model = ClientConsent
        fields = [
            "id",
            "tenant",
            "client",
            "consent_type",
            "granted",
            "granted_at",
            "revoked_at",
            "text_version",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["granted_at", "revoked_at"]

    def _stamp(self, validated, instance=None):
        granted = validated.get("granted", getattr(instance, "granted", False))
        if granted and not getattr(instance, "granted", False):
            validated["granted_at"], validated["revoked_at"] = timezone.now(), None
        elif not granted and getattr(instance, "granted", False):
            validated["revoked_at"] = timezone.now()
        return validated

    def create(self, validated):
        return super().create(self._stamp(validated))

    def update(self, instance, validated):
        return super().update(instance, self._stamp(validated, instance))


class IdentityCheckSerializer(TenantModelSerializer):
    id_number = serializers.CharField(
        write_only=True, required=True, help_text="Full ID number; only a masked form is stored."
    )
    evidence_file = serializers.FileField(write_only=True, required=False)
    evidence_document = serializers.PrimaryKeyRelatedField(
        queryset=Document.objects.all(), required=False, allow_null=True
    )
    client_name = serializers.CharField(source="client.full_name", read_only=True)
    reviewer_name = serializers.CharField(source="reviewer.full_name", read_only=True, default=None)
    is_expired = serializers.SerializerMethodField()

    class Meta:
        model = IdentityCheck
        fields = [
            "id",
            "tenant",
            "client",
            "client_name",
            "id_type",
            "id_number",
            "id_number_masked",
            "evidence_document",
            "evidence_file",
            "status",
            "method",
            "reviewer",
            "reviewer_name",
            "reviewed_at",
            "expires_at",
            "is_expired",
            "rejection_reason",
            "is_demo",
            "provider_reference",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id_number_masked",
            "status",
            "method",
            "reviewer",
            "reviewed_at",
            "expires_at",
            "rejection_reason",
            "is_demo",
            "provider_reference",
        ]

    def get_is_expired(self, obj) -> bool:
        return obj.status == IdentityCheck.Status.EXPIRED or bool(
            obj.status == IdentityCheck.Status.VERIFIED and obj.expires_at and obj.expires_at <= timezone.now()
        )


class IdentityReviewSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=["verify", "reject", "simulate"])
    rejection_reason = serializers.CharField(required=False, allow_blank=True, default="")
    expires_at = serializers.DateTimeField(required=False, allow_null=True)

    def validate(self, attrs):
        if attrs["decision"] == "reject" and not attrs.get("rejection_reason", "").strip():
            raise serializers.ValidationError({"rejection_reason": "A rejection reason is required."})
        return attrs


class ClientSerializer(TenantModelSerializer):
    consents = ClientConsentSerializer(many=True, read_only=True)
    latest_identity_check = serializers.SerializerMethodField()
    matters = serializers.SerializerMethodField()
    display_name = serializers.CharField(read_only=True)

    class Meta:
        model = Client
        fields = [
            "id",
            "tenant",
            "client_type",
            "full_name",
            "company_name",
            "display_name",
            "email",
            "phone",
            "address",
            "portal_user",
            "identification_status",
            "notes",
            "consents",
            "latest_identity_check",
            "matters",
            "created_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["identification_status", "portal_user", "created_by"]

    def validate(self, attrs):
        ctype = attrs.get("client_type", getattr(self.instance, "client_type", Client.ClientType.INDIVIDUAL))
        company = attrs.get("company_name", getattr(self.instance, "company_name", ""))
        if ctype == Client.ClientType.BUSINESS and not company:
            raise serializers.ValidationError({"company_name": "Business clients need a company name."})
        return attrs

    def get_latest_identity_check(self, obj) -> dict:
        # Uses the ordered prefetch from ClientViewSet (no per-row query); falls back to a query otherwise.
        checks = getattr(obj, "checks_desc", None)
        if checks is not None:
            check = checks[0] if checks else None
        else:
            check = obj.identity_checks.order_by("-created_at", "-id").first()
        if not check:
            return None
        return {
            "id": check.id,
            "status": check.status,
            "id_type": check.id_type,
            "expires_at": check.expires_at,
            "reviewed_at": check.reviewed_at,
        }

    def get_matters(self, obj) -> list[dict]:
        matters = sorted(obj.matters.all(), key=lambda m: m.created_at, reverse=True)[:50]
        return [{"id": m.id, "matter_number": m.matter_number, "title": m.title, "status": m.status} for m in matters]

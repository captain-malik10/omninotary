from rest_framework import serializers

from accounts.models import Office, User
from clients.models import Client
from core.serializers import TenantModelSerializer

from .models import Appointment, Availability, Service
from .services import TRANSITIONS

MODES = [m for m, _ in Appointment.Mode.choices]


class ServiceSerializer(TenantModelSerializer):
    class Meta:
        model = Service
        fields = [
            "id",
            "tenant",
            "name",
            "category",
            "description",
            "base_price",
            "tax_rate",
            "duration_minutes",
            "required_documents",
            "modes",
            "is_public",
            "is_active",
            "created_at",
            "updated_at",
        ]

    def validate_modes(self, value):
        bad = [m for m in value or [] if m not in MODES]
        if bad:
            raise serializers.ValidationError(f"Unknown modes: {bad}. Allowed: {MODES}")
        return value

    def validate_required_documents(self, value):
        from documents.models import Document

        allowed = {c for c, _ in Document.Category.choices}
        bad = [c for c in value or [] if c not in allowed]
        if bad:
            raise serializers.ValidationError(f"Unknown document categories: {bad}. Allowed: {sorted(allowed)}")
        return value

    def validate(self, attrs):
        for f in ("base_price", "tax_rate"):
            if f in attrs and attrs[f] < 0:
                raise serializers.ValidationError({f: "Must be zero or positive."})
        if attrs.get("tax_rate", 0) > 100:
            raise serializers.ValidationError({"tax_rate": "Percent must be ≤ 100."})
        return attrs


class PublicServiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Service
        fields = [
            "id",
            "name",
            "category",
            "description",
            "base_price",
            "tax_rate",
            "duration_minutes",
            "required_documents",
            "modes",
        ]


class AvailabilitySerializer(TenantModelSerializer):
    notary_name = serializers.CharField(source="notary.full_name", read_only=True)

    class Meta:
        model = Availability
        fields = [
            "id",
            "tenant",
            "notary",
            "notary_name",
            "office",
            "weekday",
            "start_time",
            "end_time",
            "created_at",
            "updated_at",
        ]

    def validate(self, attrs):
        notary = attrs.get("notary", getattr(self.instance, "notary", None))
        if notary is not None and notary.role_id != "notary":
            raise serializers.ValidationError({"notary": "User is not a notary."})
        start = attrs.get("start_time", getattr(self.instance, "start_time", None))
        end = attrs.get("end_time", getattr(self.instance, "end_time", None))
        if start and end and end <= start:
            raise serializers.ValidationError({"end_time": "End time must be after start time."})
        return attrs


class AppointmentSerializer(TenantModelSerializer):
    client_name = serializers.CharField(source="client.display_name", read_only=True)
    service_name = serializers.CharField(source="service.name", read_only=True)
    notary_name = serializers.CharField(source="notary.full_name", read_only=True, default=None)
    allowed_actions = serializers.SerializerMethodField()

    class Meta:
        model = Appointment
        fields = [
            "id",
            "tenant",
            "client",
            "client_name",
            "service",
            "service_name",
            "office",
            "notary",
            "notary_name",
            "mode",
            "start_at",
            "end_at",
            "status",
            "fee",
            "notes",
            "status_reason",
            "confirmed_by",
            "confirmed_at",
            "reminder_sent_at",
            "allowed_actions",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["end_at", "status", "status_reason", "confirmed_by", "confirmed_at", "reminder_sent_at"]

    def get_allowed_actions(self, obj) -> list[str]:
        return [a for a, (sources, _) in TRANSITIONS.items() if obj.status in sources and a != "complete"]


class AppointmentPatchSerializer(serializers.Serializer):
    """PATCH /api/appointments/{id}: either `action` (or target `status`) for a transition, or plain field edits."""

    action = serializers.ChoiceField(choices=list(TRANSITIONS), required=False)
    status = serializers.ChoiceField(choices=Appointment.Status.choices, required=False)
    status_reason = serializers.CharField(required=False, allow_blank=True)
    notary = serializers.PrimaryKeyRelatedField(queryset=User.objects.all(), required=False, allow_null=True)
    office = serializers.PrimaryKeyRelatedField(queryset=Office.objects.all(), required=False, allow_null=True)
    fee = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, allow_null=True, min_value=0)
    start_at = serializers.DateTimeField(required=False)
    end_at = serializers.DateTimeField(required=False)
    notes = serializers.CharField(required=False, allow_blank=True)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        tenant = self.context.get("tenant")
        if tenant is not None:
            self.fields["notary"].queryset = User.objects.filter(tenant=tenant)
            self.fields["office"].queryset = Office.objects.filter(tenant=tenant)


class AppointmentCreateSerializer(serializers.Serializer):
    client = serializers.PrimaryKeyRelatedField(queryset=Client.objects.all(), required=False)
    service = serializers.PrimaryKeyRelatedField(queryset=Service.objects.all())
    office = serializers.PrimaryKeyRelatedField(queryset=Office.objects.all(), required=False, allow_null=True)
    notary = serializers.PrimaryKeyRelatedField(queryset=User.objects.all(), required=False, allow_null=True)
    mode = serializers.ChoiceField(choices=Appointment.Mode.choices, default=Appointment.Mode.IN_PERSON)
    start_at = serializers.DateTimeField()
    notes = serializers.CharField(required=False, allow_blank=True, default="")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        tenant = self.context.get("tenant")
        if tenant is not None:
            self.fields["client"].queryset = Client.objects.filter(tenant=tenant)
            self.fields["service"].queryset = Service.objects.filter(tenant=tenant, is_active=True)
            self.fields["office"].queryset = Office.objects.filter(tenant=tenant)
            self.fields["notary"].queryset = User.objects.filter(tenant=tenant)

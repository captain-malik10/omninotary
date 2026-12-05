from rest_framework import serializers

from core.serializers import TenantModelSerializer

from .models import NotarialAct, NotaryJournalEntry, SignatureRecord


class NotarialActSerializer(TenantModelSerializer):
    client_name = serializers.CharField(source="client.display_name", read_only=True)
    notary_name = serializers.CharField(source="notary.full_name", read_only=True)
    journal_references = serializers.SerializerMethodField()

    class Meta:
        model = NotarialAct
        fields = [
            "id",
            "tenant",
            "appointment",
            "client",
            "client_name",
            "service",
            "notary",
            "notary_name",
            "act_type",
            "status",
            "location",
            "mode",
            "parties",
            "evidence",
            "identity_check",
            "outcome",
            "performed_at",
            "completed_at",
            "journal_references",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["status", "performed_at", "completed_at"]
        extra_kwargs = {"client": {"required": False}, "notary": {"required": False}}

    def get_journal_references(self, obj) -> list[str]:
        return [e.reference for e in sorted(obj.journal_entries.all(), key=lambda e: e.sequence_number)]

    def validate_parties(self, value):
        if not isinstance(value, list) or any(not isinstance(p, dict) or not p.get("name") for p in value):
            raise serializers.ValidationError('Parties must be a list of objects with at least a "name".')
        return value

    def validate(self, attrs):
        appt = attrs.get("appointment")
        if appt is not None:
            attrs.setdefault("client", appt.client)
            attrs.setdefault("service", appt.service)
            attrs.setdefault("mode", appt.mode)
            if appt.notary_id:
                attrs.setdefault("notary", appt.notary)
            if appt.office_id and not attrs.get("location"):
                attrs["location"] = appt.office.name
        if self.instance is None and not attrs.get("client"):
            raise serializers.ValidationError({"client": "Client (or appointment) is required."})
        client = attrs.get("client", getattr(self.instance, "client", None))
        if appt is not None and client is not None and appt.client_id != client.pk:
            raise serializers.ValidationError({"appointment": "Appointment belongs to another client."})
        notary = attrs.get("notary")
        if notary is not None and notary.role_id != "notary":
            raise serializers.ValidationError({"notary": "User is not a notary."})
        for doc in attrs.get("evidence", []):
            if doc.client_id not in (None, client.pk if client else None):
                raise serializers.ValidationError({"evidence": f"Document {doc.pk} belongs to another client."})
        chk = attrs.get("identity_check")
        if chk is not None and client is not None and chk.client_id != client.pk:
            raise serializers.ValidationError({"identity_check": "Identity check belongs to another client."})
        return attrs


class NotaryJournalEntrySerializer(serializers.ModelSerializer):
    recorded_by_name = serializers.CharField(source="recorded_by.full_name", read_only=True)
    supersedes_reference = serializers.CharField(source="supersedes.reference", read_only=True, default=None)
    act_type = serializers.CharField(source="act.act_type", read_only=True)
    notary = serializers.IntegerField(source="act.notary_id", read_only=True)

    class Meta:
        model = NotaryJournalEntry
        fields = [
            "id",
            "tenant",
            "act",
            "act_type",
            "notary",
            "reference",
            "sequence_number",
            "entry_type",
            "supersedes",
            "supersedes_reference",
            "snapshot",
            "correction_reason",
            "recorded_by",
            "recorded_by_name",
            "recorded_at",
            "created_at",
        ]
        read_only_fields = fields


class CorrectionSerializer(serializers.Serializer):
    reason = serializers.CharField()
    changes = serializers.DictField(help_text='Corrected snapshot fields, e.g. {"location": "Office B"}')


class SignatureRecordSerializer(TenantModelSerializer):
    class Meta:
        model = SignatureRecord
        fields = [
            "id",
            "tenant",
            "act",
            "document",
            "document_version",
            "signer_name",
            "signer_role",
            "signer_user",
            "signature_type",
            "seal_identifier",
            "is_demo",
            "legally_compliant",
            "provider_reference",
            "signed_at",
            "metadata",
            "created_at",
        ]
        read_only_fields = ["is_demo", "legally_compliant", "provider_reference"]

    def validate(self, attrs):
        if not attrs.get("act") and not attrs.get("document"):
            raise serializers.ValidationError("A signature record must reference an act or a document.")
        if attrs.get("signature_type") == SignatureRecord.SignatureType.SEAL and not attrs.get("seal_identifier"):
            raise serializers.ValidationError({"seal_identifier": "Seal records need a seal identifier."})
        return attrs

    def create(self, validated):
        validated["is_demo"] = validated.get("signature_type") == SignatureRecord.SignatureType.DEMO_ESIGNATURE
        validated["legally_compliant"] = False  # never claimed by default (PDF §3)
        return super().create(validated)

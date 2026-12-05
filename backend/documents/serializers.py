from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from clients.models import Client
from core.serializers import TenantModelSerializer
from matters.models import LegalMatter
from notary.models import NotarialAct
from scheduling.models import Appointment

from .models import Document, DocumentRequest, DocumentVersion, Template


class DocumentVersionSerializer(serializers.ModelSerializer):
    uploaded_by_name = serializers.CharField(source="uploaded_by.full_name", read_only=True, default=None)

    class Meta:
        model = DocumentVersion
        fields = [
            "id",
            "document",
            "version_number",
            "original_filename",
            "size_bytes",
            "mime_type",
            "sha256",
            "uploaded_by",
            "uploaded_by_name",
            "change_note",
            "created_at",
        ]
        read_only_fields = fields


class DocumentSerializer(TenantModelSerializer):
    latest_version = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = [
            "id",
            "tenant",
            "client",
            "matter",
            "act",
            "appointment",
            "title",
            "category",
            "tags",
            "folder",
            "visibility",
            "is_sensitive",
            "current_version_number",
            "latest_version",
            "uploaded_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["current_version_number", "uploaded_by", "client", "matter", "act", "appointment"]

    @extend_schema_field(DocumentVersionSerializer(allow_null=True))
    def get_latest_version(self, obj):
        versions = sorted(obj.versions.all(), key=lambda x: x.version_number, reverse=True)
        v = versions[0] if versions else None
        return DocumentVersionSerializer(v).data if v else None


class ClientDocumentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Document
        fields = [
            "id",
            "title",
            "category",
            "tags",
            "current_version_number",
            "matter",
            "appointment",
            "created_at",
            "updated_at",
        ]


class DocumentUploadSerializer(serializers.Serializer):
    file = serializers.FileField()
    document = serializers.PrimaryKeyRelatedField(
        queryset=Document.objects.all(), required=False, help_text="Existing document → adds a new version."
    )
    title = serializers.CharField(max_length=255, required=False)
    category = serializers.ChoiceField(choices=Document.Category.choices, default=Document.Category.OTHER)
    tags = serializers.ListField(
        child=serializers.CharField(max_length=200),
        required=False,
        help_text="Tags (repeat the field, or comma-separated).",
    )
    folder = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    visibility = serializers.ChoiceField(choices=Document.Visibility.choices, required=False)
    is_sensitive = serializers.BooleanField(required=False, default=False)
    client = serializers.PrimaryKeyRelatedField(queryset=Client.objects.all(), required=False, allow_null=True)
    matter = serializers.PrimaryKeyRelatedField(queryset=LegalMatter.objects.all(), required=False, allow_null=True)
    act = serializers.PrimaryKeyRelatedField(queryset=NotarialAct.objects.all(), required=False, allow_null=True)
    appointment = serializers.PrimaryKeyRelatedField(
        queryset=Appointment.objects.all(), required=False, allow_null=True
    )
    document_request = serializers.PrimaryKeyRelatedField(
        queryset=DocumentRequest.objects.all(), required=False, allow_null=True
    )
    change_note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        tenant = self.context.get("tenant")
        if tenant is not None:
            for name in ("document", "client", "matter", "act", "appointment", "document_request"):
                f = self.fields[name]
                f.queryset = f.queryset.filter(tenant=tenant)


class TemplateSerializer(TenantModelSerializer):
    class Meta:
        model = Template
        fields = [
            "id",
            "tenant",
            "name",
            "category",
            "body",
            "fields",
            "status",
            "version",
            "created_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["status", "version", "created_by"]

    def validate_fields(self, value):
        if not isinstance(value, list):
            raise serializers.ValidationError("fields must be a list.")
        for f in value:
            if not isinstance(f, dict) or not f.get("name") or not str(f["name"]).isidentifier():
                raise serializers.ValidationError('Each field needs a valid identifier "name".')
        return value


class TemplateRenderSerializer(serializers.Serializer):
    values = serializers.DictField(child=serializers.CharField(allow_blank=True), default=dict)


class TemplateSubmitSerializer(serializers.Serializer):
    approver = serializers.IntegerField()


class TemplateExportSerializer(serializers.Serializer):
    values = serializers.DictField(child=serializers.CharField(allow_blank=True), default=dict)
    title = serializers.CharField(max_length=255, required=False)
    client = serializers.PrimaryKeyRelatedField(queryset=Client.objects.all(), required=False, allow_null=True)
    matter = serializers.PrimaryKeyRelatedField(queryset=LegalMatter.objects.all(), required=False, allow_null=True)
    act = serializers.PrimaryKeyRelatedField(queryset=NotarialAct.objects.all(), required=False, allow_null=True)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        tenant = self.context.get("tenant")
        if tenant is not None:
            for name in ("client", "matter", "act"):
                self.fields[name].queryset = self.fields[name].queryset.filter(tenant=tenant)


class DocumentRequestSerializer(TenantModelSerializer):
    client_name = serializers.CharField(source="client.display_name", read_only=True)

    class Meta:
        model = DocumentRequest
        fields = [
            "id",
            "tenant",
            "client",
            "client_name",
            "matter",
            "appointment",
            "title",
            "description",
            "category",
            "status",
            "due_date",
            "requested_by",
            "fulfilled_document",
            "fulfilled_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["status", "requested_by", "fulfilled_document", "fulfilled_at"]

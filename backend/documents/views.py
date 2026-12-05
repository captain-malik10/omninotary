from django.http import FileResponse
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User
from audit.services import log_event
from core import roles
from core.mixins import TenantScopedViewSetMixin
from core.permissions import HasAnyRole, IsStaff

from . import services
from .models import Document, DocumentRequest, Template
from .serializers import (
    DocumentRequestSerializer,
    DocumentSerializer,
    DocumentUploadSerializer,
    DocumentVersionSerializer,
    TemplateExportSerializer,
    TemplateRenderSerializer,
    TemplateSerializer,
    TemplateSubmitSerializer,
)

CLIENT_UPLOAD_CATEGORIES = {
    Document.Category.IDENTITY,
    Document.Category.ORIGINAL_DOCUMENT,
    Document.Category.SUPPORTING,
    Document.Category.CORRESPONDENCE,
    Document.Category.OTHER,
}


def handle_upload(request, tenant, data):
    """Shared by /api/documents/upload and /api/portal/documents/upload."""
    user = request.user
    is_client = user.role_id == roles.CLIENT
    doc_request = data.get("document_request")
    if is_client:
        client = getattr(user, "client_profile", None)
        if client is None:
            raise PermissionDenied("No client profile is linked to this account.")
        if data.get("category", Document.Category.OTHER) not in CLIENT_UPLOAD_CATEGORIES:
            raise ValidationError({"category": "Clients cannot upload documents of this category."})
        for f in ("matter", "appointment"):
            obj = data.get(f)
            if obj is not None and obj.client_id != client.pk:
                raise PermissionDenied(f"That {f} does not belong to you.")
        if data.get("act") is not None:
            raise PermissionDenied("Clients cannot attach documents to notarial acts.")
        if doc_request is not None and doc_request.client_id != client.pk:
            raise PermissionDenied("That document request is not yours.")
        data["client"] = client
        data["visibility"] = Document.Visibility.CLIENT_VISIBLE
        data["is_sensitive"] = data.get("category") == Document.Category.IDENTITY

    existing = data.get("document")
    if existing is not None:
        if not services.can_access_document(user, existing):
            raise PermissionDenied("You cannot add versions to this document.")
        version = services.add_version(request, existing, data["file"], change_note=data.get("change_note", ""))
        document = existing
    else:
        matter = data.get("matter")
        client = data.get("client") or (matter.client if matter else None)
        act = data.get("act")
        if act is not None:
            client = client or act.client
        appointment = data.get("appointment")
        if appointment is not None:
            client = client or appointment.client
        if doc_request is not None:
            client = client or doc_request.client
        document, version = services.create_document(
            request,
            tenant=tenant,
            uploaded=data["file"],
            title=data.get("title"),
            category=data.get("category", Document.Category.OTHER),
            tags=services.parse_tags(data.get("tags")),
            folder=data.get("folder", ""),
            client=client,
            matter=matter,
            act=act,
            appointment=appointment,
            visibility=data.get("visibility") or Document.Visibility.STAFF_ONLY,
            is_sensitive=data.get("is_sensitive", False),
            change_note=data.get("change_note", ""),
        )
        if act is not None and not is_client:
            act.evidence.add(document)
            log_event(request, "notarial_act.evidence_added", act, metadata={"document": document.pk})
    if doc_request is not None:
        services.fulfil_document_request(request, doc_request, document)
    return document, version


class DocumentViewSet(
    TenantScopedViewSetMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """POST /api/documents/upload, GET /api/documents/{id}/versions, signed download/preview URLs.
    Search: ?search= (title), ?tag=, ?category=, ?folder=, ?client=, ?matter=."""

    queryset = Document.objects.select_related("client", "matter", "act").prefetch_related("versions__uploaded_by")
    serializer_class = DocumentSerializer
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    http_method_names = ["get", "post", "patch", "head", "options"]
    client_lookup = "client__portal_user"
    action_permissions = {
        "partial_update": [IsStaff],
        "update": [IsStaff],
        "*": [HasAnyRole(*roles.STAFF_ROLES, roles.CLIENT)],
    }
    filterset_fields = ["category", "folder", "client", "matter", "act", "appointment", "visibility", "is_sensitive"]
    search_fields = ["title", "folder"]
    ordering_fields = ["updated_at", "title", "created_at"]

    def get_queryset(self):
        qs = (
            services.visible_documents(self.request.user, super().get_queryset())
            if not getattr(self, "swagger_fake_view", False)
            else super().get_queryset()
        )
        tag = self.request.query_params.get("tag")
        if tag:
            qs = qs.filter(tags__contains=[tag.lower()])
        return qs

    @extend_schema(
        summary="Upload a document or a new version (PDF §6)",
        request={"multipart/form-data": DocumentUploadSerializer},
        responses={201: DocumentSerializer},
    )
    @action(detail=False, methods=["post"], parser_classes=[MultiPartParser, FormParser])
    def upload(self, request):
        s = DocumentUploadSerializer(data=request.data, context=self.get_serializer_context())
        s.is_valid(raise_exception=True)
        document, version = handle_upload(request, self.get_request_tenant(), dict(s.validated_data))
        data = DocumentSerializer(document, context=self.get_serializer_context()).data
        data["version"] = DocumentVersionSerializer(version).data
        return Response(data, status=status.HTTP_201_CREATED)

    @extend_schema(
        summary="Version history of a document (PDF §6)", responses={200: DocumentVersionSerializer(many=True)}
    )
    @action(detail=True, methods=["get"])
    def versions(self, request, pk=None):
        doc = self.get_object()
        return Response(DocumentVersionSerializer(doc.versions.order_by("-version_number"), many=True).data)

    @extend_schema(
        parameters=[
            OpenApiParameter("version", int),
            OpenApiParameter("disposition", str, enum=["inline", "attachment"]),
        ],
        responses={200: dict},
    )
    @action(detail=True, methods=["get"], url_path="download-url")
    def download_url(self, request, pk=None):
        """Short-lived (5 min) signed URL for preview (inline) or download, issued after permission checks."""
        doc = self.get_object()
        if not services.can_access_document(request.user, doc):
            raise PermissionDenied("You cannot access this document.")
        number = request.query_params.get("version")
        versions = doc.versions.all()
        version = (
            versions.filter(version_number=number).first() if number else versions.order_by("-version_number").first()
        )
        if version is None:
            raise ValidationError({"version": "No such version."})
        disposition = request.query_params.get("disposition", "attachment")
        url = services.make_download_url(request, request.user, version, disposition)
        log_event(
            request,
            "document.download_url_issued",
            doc,
            metadata={"version": version.version_number, "disposition": disposition},
        )
        from django.conf import settings

        return Response(
            {
                "url": url,
                "expires_in": settings.SIGNED_URL_MAX_AGE,
                "version": version.version_number,
                "mime_type": version.mime_type,
            }
        )


class SignedFileView(APIView):
    """GET /api/files/{token} — serves a file only with a valid, unexpired signed token (media is never public)."""

    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    @extend_schema(responses={(200, "application/octet-stream"): bytes}, auth=[])
    def get(self, request, token):
        version, disposition, user_id = services.resolve_download_token(token)
        user = User.objects.filter(pk=user_id, is_active=True).first()
        if user is None or not services.can_access_document(user, version.document):
            from core.exceptions import WorkflowError

            raise WorkflowError("forbidden", "Access to this file has been revoked.", status_code=403)
        log_event(
            request,
            "document.downloaded",
            version.document,
            actor=user,
            metadata={"version": version.version_number, "disposition": disposition},
        )
        try:
            fh = version.file.open("rb")
        except FileNotFoundError:
            from core.exceptions import WorkflowError

            # Hosts without a persistent disk lose uploads on restart (D79): structured 404 instead of a 500.
            raise WorkflowError("file_unavailable", "The stored file is no longer available.", status_code=404)
        response = FileResponse(
            fh,
            content_type=version.mime_type,
            as_attachment=disposition != "inline",
            filename=version.original_filename or f"document-v{version.version_number}",
        )
        response["Cache-Control"] = "private, no-store"
        response["X-Content-Type-Options"] = "nosniff"
        return response


class TemplateViewSet(TenantScopedViewSetMixin, viewsets.ModelViewSet):
    """Templates with {{field}} placeholders: render → submit-review → (approval) → export-pdf."""

    queryset = Template.objects.all()
    serializer_class = TemplateSerializer
    action_permissions = {
        "list": [IsStaff],
        "retrieve": [IsStaff],
        "render": [IsStaff],
        "*": [HasAnyRole(*roles.LEGAL_ROLES, roles.NOTARY)],
    }
    filterset_fields = ["category", "status"]
    search_fields = ["name", "body"]

    def perform_create(self, serializer):
        instance = serializer.save(tenant=self.get_request_tenant(), created_by=self.request.user)
        log_event(self.request, "template.created", instance)

    def perform_update(self, serializer):
        tpl = serializer.instance
        content_changed = any(k in serializer.validated_data for k in ("body", "fields"))
        if content_changed and tpl.status != Template.Status.DRAFT:
            # Editing an approved / in-review template creates a new draft version (approval must be redone).
            serializer.validated_data["status"] = Template.Status.DRAFT
            serializer.validated_data["version"] = tpl.version + 1
        super().perform_update(serializer)

    @extend_schema(request=TemplateRenderSerializer, responses={200: dict})
    @action(detail=True, methods=["post"])
    def render(self, request, pk=None):
        s = TemplateRenderSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        text, unknown = services.render_template(self.get_object(), s.validated_data["values"])
        return Response({"rendered": text, "unfilled_placeholders": unknown})

    @extend_schema(request=TemplateSubmitSerializer, responses={200: dict})
    @action(detail=True, methods=["post"], url_path="submit-review")
    def submit_review(self, request, pk=None):
        tpl = self.get_object()
        s = TemplateSubmitSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        approver = User.objects.filter(
            pk=s.validated_data["approver"],
            tenant=tpl.tenant,
            role_id__in=[roles.LAWYER, roles.FIRM_ADMIN, roles.NOTARY],
        ).first()
        if approver is None:
            raise ValidationError({"approver": "Approver must be a lawyer, notary or firm admin of this firm."})
        approval = services.submit_template_for_review(request, tpl, approver)
        return Response({"template": TemplateSerializer(tpl).data, "approval": approval.pk})

    @extend_schema(request=TemplateExportSerializer, responses={201: DocumentSerializer})
    @action(detail=True, methods=["post"], url_path="export-pdf")
    def export_pdf(self, request, pk=None):
        s = TemplateExportSerializer(data=request.data, context=self.get_serializer_context())
        s.is_valid(raise_exception=True)
        d = s.validated_data
        doc, version = services.export_template_pdf(
            request,
            self.get_object(),
            d["values"],
            title=d.get("title"),
            client=d.get("client"),
            matter=d.get("matter"),
            act=d.get("act"),
        )
        data = DocumentSerializer(doc).data
        data["version"] = DocumentVersionSerializer(version).data
        return Response(data, status=status.HTTP_201_CREATED)


class DocumentRequestViewSet(TenantScopedViewSetMixin, viewsets.ModelViewSet):
    """Requested uploads: staff ask a client for a document; the client fulfils it by uploading."""

    queryset = DocumentRequest.objects.select_related("client", "fulfilled_document", "requested_by")
    serializer_class = DocumentRequestSerializer
    client_lookup = "client__portal_user"
    action_permissions = {
        "list": [HasAnyRole(*roles.STAFF_ROLES, roles.CLIENT)],
        "retrieve": [HasAnyRole(*roles.STAFF_ROLES, roles.CLIENT)],
        "*": [IsStaff],
    }
    filterset_fields = ["client", "matter", "appointment", "status"]
    audit_prefix = "document_request"

    def perform_create(self, serializer):
        instance = serializer.save(tenant=self.get_request_tenant(), requested_by=self.request.user)
        log_event(self.request, "document_request.created", instance)
        from comms.models import Notification
        from comms.services import notify_client

        notify_client(
            instance.client,
            type=Notification.Type.DOCUMENT_REQUEST,
            title=f"Document requested: {instance.title}",
            body=instance.description,
            link="/portal/document-requests",
        )

    @extend_schema(
        request={"application/json": {"type": "object", "properties": {"document": {"type": "integer"}}}},
        responses={200: DocumentRequestSerializer},
    )
    @action(detail=True, methods=["post"])
    def fulfil(self, request, pk=None):
        dr = self.get_object()
        doc = Document.objects.filter(pk=request.data.get("document"), tenant=dr.tenant).first()
        if doc is None:
            raise ValidationError({"document": "Unknown document."})
        return Response(self.get_serializer(services.fulfil_document_request(request, dr, doc)).data)

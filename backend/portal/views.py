"""Client portal (/api/portal/…): bookings, matters, invoices (+ test-mode pay), documents, requested uploads,
secure messages, notifications, identity evidence and a status timeline. Every query is bound to the
requesting client's own records."""

from django.db.models import Q
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from audit.models import AuditEvent
from audit.services import log_event
from billing import services as billing_services
from billing.models import Invoice
from billing.serializers import InvoiceSerializer, PaymentSerializer, PaySerializer
from clients.models import ClientConsent, IdentityCheck
from clients.serializers import ClientConsentSerializer, ClientSerializer, IdentityCheckSerializer
from clients.services import create_identity_check
from comms import services as comms_services
from comms.models import Message
from comms.serializers import ClientMessageSerializer
from core.permissions import IsClient
from documents import services as doc_services
from documents.models import Document, DocumentRequest
from documents.serializers import (
    ClientDocumentSerializer,
    DocumentRequestSerializer,
    DocumentUploadSerializer,
    DocumentVersionSerializer,
)
from documents.views import handle_upload
from matters.models import LegalMatter
from matters.serializers import ClientMatterSerializer
from scheduling import services as scheduling_services
from scheduling.models import Appointment
from scheduling.serializers import AppointmentCreateSerializer, AppointmentSerializer


def client_of(request):
    client = getattr(request.user, "client_profile", None)
    if client is None or client.tenant_id != request.user.tenant_id:
        raise PermissionDenied("No client profile is linked to this account.")
    return client


class PortalMixin:
    permission_classes = [IsClient]

    @property
    def client(self):
        if not hasattr(self, "_client"):
            self._client = client_of(self.request)
        return self._client

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx["tenant"] = self.request.user.tenant if self.request.user.is_authenticated else None
        return ctx


class PortalProfileView(PortalMixin, APIView):
    @extend_schema(responses={200: ClientSerializer})
    def get(self, request):
        client = client_of(request)
        return Response(ClientSerializer(client, context={"request": request, "tenant": request.user.tenant}).data)


class ConsentInputSerializer(serializers.Serializer):
    consent_type = serializers.ChoiceField(choices=ClientConsent.ConsentType.choices)
    granted = serializers.BooleanField()
    text_version = serializers.CharField(max_length=32, default="v1")


class PortalConsentView(PortalMixin, APIView):
    @extend_schema(request=ConsentInputSerializer, responses={201: ClientConsentSerializer})
    def post(self, request):
        client = client_of(request)
        s = ConsentInputSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        now = timezone.now()
        consent = ClientConsent.objects.create(
            tenant=client.tenant,
            client=client,
            consent_type=d["consent_type"],
            granted=d["granted"],
            granted_at=now if d["granted"] else None,
            revoked_at=None if d["granted"] else now,
            text_version=d["text_version"],
        )
        log_event(
            request, "consent.recorded", consent, metadata={"type": consent.consent_type, "granted": consent.granted}
        )
        return Response(ClientConsentSerializer(consent).data, status=status.HTTP_201_CREATED)


class PortalAppointmentViewSet(PortalMixin, viewsets.ReadOnlyModelViewSet):
    serializer_class = AppointmentSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Appointment.objects.none()
        return (
            Appointment.objects.filter(client=self.client)
            .select_related("client", "service", "notary", "office")
            .order_by("-start_at")
        )

    @extend_schema(request=AppointmentCreateSerializer, responses={201: AppointmentSerializer})
    def create(self, request):
        s = AppointmentCreateSerializer(data=request.data, context=self.get_serializer_context())
        s.is_valid(raise_exception=True)
        d = s.validated_data
        appt = scheduling_services.create_appointment(
            request,
            tenant=self.client.tenant,
            client=self.client,
            service=d["service"],
            start_at=d["start_at"],
            mode=d["mode"],
            office=d.get("office"),
            notes=d.get("notes", ""),
        )
        return Response(AppointmentSerializer(appt).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        request={"application/json": {"type": "object", "properties": {"status_reason": {"type": "string"}}}},
        responses={200: AppointmentSerializer},
    )
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        appt = scheduling_services.apply_transition(
            request, self.get_object(), "cancel", {"status_reason": request.data.get("status_reason", "")}
        )
        return Response(AppointmentSerializer(appt).data)


class PortalMatterViewSet(PortalMixin, viewsets.ReadOnlyModelViewSet):
    serializer_class = ClientMatterSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return LegalMatter.objects.none()
        return (
            LegalMatter.objects.filter(client=self.client)
            .select_related("responsible_lawyer")
            .prefetch_related("deadlines")
            .order_by("-created_at")
        )


class PortalInvoiceViewSet(PortalMixin, viewsets.ReadOnlyModelViewSet):
    serializer_class = InvoiceSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Invoice.objects.none()
        return (
            Invoice.objects.filter(client=self.client)
            .exclude(status=Invoice.Status.DRAFT)
            .select_related("client")
            .prefetch_related("lines", "payments")
            .order_by("-created_at")
        )

    @extend_schema(request=PaySerializer, responses={201: PaymentSerializer})
    @action(detail=True, methods=["post"])
    def pay(self, request, pk=None):
        s = PaySerializer(data=request.data)
        s.is_valid(raise_exception=True)
        payment = billing_services.pay_invoice(
            request, self.get_object(), s.validated_data.get("amount"), s.validated_data["method"]
        )
        return Response(PaymentSerializer(payment).data, status=status.HTTP_201_CREATED)


class PortalDocumentViewSet(PortalMixin, viewsets.ReadOnlyModelViewSet):
    serializer_class = ClientDocumentSerializer
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Document.objects.none()
        return Document.objects.filter(client=self.client, visibility=Document.Visibility.CLIENT_VISIBLE).order_by(
            "-updated_at"
        )

    @extend_schema(request={"multipart/form-data": DocumentUploadSerializer}, responses={201: ClientDocumentSerializer})
    @action(detail=False, methods=["post"], parser_classes=[MultiPartParser, FormParser])
    def upload(self, request):
        s = DocumentUploadSerializer(data=request.data, context=self.get_serializer_context())
        s.is_valid(raise_exception=True)
        doc, version = handle_upload(request, self.client.tenant, dict(s.validated_data))
        data = ClientDocumentSerializer(doc).data
        data["version"] = DocumentVersionSerializer(version).data
        return Response(data, status=status.HTTP_201_CREATED)

    @extend_schema(responses={200: DocumentVersionSerializer(many=True)})
    @action(detail=True, methods=["get"])
    def versions(self, request, pk=None):
        return Response(
            DocumentVersionSerializer(self.get_object().versions.order_by("-version_number"), many=True).data
        )

    @extend_schema(responses={200: dict})
    @action(detail=True, methods=["get"], url_path="download-url")
    def download_url(self, request, pk=None):
        doc = self.get_object()
        version = doc.versions.order_by("-version_number").first()
        if version is None:
            raise ValidationError({"version": "No file."})
        url = doc_services.make_download_url(
            request, request.user, version, request.query_params.get("disposition", "attachment")
        )
        log_event(request, "document.download_url_issued", doc, metadata={"version": version.version_number})
        from django.conf import settings

        return Response({"url": url, "expires_in": settings.SIGNED_URL_MAX_AGE})


class PortalDocumentRequestViewSet(PortalMixin, viewsets.ReadOnlyModelViewSet):
    serializer_class = DocumentRequestSerializer
    parser_classes = [MultiPartParser, FormParser]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return DocumentRequest.objects.none()
        return DocumentRequest.objects.filter(client=self.client).select_related("client").order_by("-created_at")

    @extend_schema(
        request={
            "multipart/form-data": {"type": "object", "properties": {"file": {"type": "string", "format": "binary"}}}
        },
        responses={200: DocumentRequestSerializer},
    )
    @action(detail=True, methods=["post"])
    def fulfil(self, request, pk=None):
        """Upload the requested file; fulfils the request."""
        dr = self.get_object()
        upload = request.FILES.get("file")
        if upload is None:
            raise ValidationError({"file": "A file is required."})
        handle_upload(
            request,
            self.client.tenant,
            {
                "file": upload,
                "category": dr.category,
                "title": dr.title,
                "matter": dr.matter,
                "appointment": dr.appointment,
                "document_request": dr,
            },
        )
        dr.refresh_from_db()
        return Response(DocumentRequestSerializer(dr).data)


class PortalMessageViewSet(PortalMixin, viewsets.ReadOnlyModelViewSet):
    """Secure messages of this client. Internal staff notes are never returned."""

    serializer_class = ClientMessageSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Message.objects.none()
        qs = Message.objects.filter(client=self.client, is_internal=False).select_related("sender")
        for f in ("matter", "appointment"):
            if self.request.query_params.get(f):
                qs = qs.filter(**{f"{f}_id": self.request.query_params[f]})
        return qs.order_by("created_at")

    @extend_schema(request=ClientMessageSerializer, responses={201: ClientMessageSerializer})
    def create(self, request):
        s = ClientMessageSerializer(data=request.data, context=self.get_serializer_context())
        s.is_valid(raise_exception=True)
        d = s.validated_data
        for f in ("matter", "appointment"):
            obj = d.get(f)
            if obj is not None and obj.client_id != self.client.pk:
                raise PermissionDenied(f"That {f} is not yours.")
        att = d.get("attachment")
        if att is not None and att.client_id != self.client.pk:
            raise PermissionDenied("That attachment is not yours.")
        msg = comms_services.post_message(
            request,
            tenant=self.client.tenant,
            client=self.client,
            sender=request.user,
            body=d["body"],
            matter=d.get("matter"),
            appointment=d.get("appointment"),
            attachment=att,
        )
        return Response(
            ClientMessageSerializer(msg, context=self.get_serializer_context()).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(request=None, responses={200: ClientMessageSerializer})
    @action(detail=True, methods=["post"])
    def read(self, request, pk=None):
        msg = self.get_object()
        if msg.read_at is None and msg.sender_id != request.user.pk:
            msg.read_at = timezone.now()
            msg.save(update_fields=["read_at", "updated_at"])
        return Response(self.get_serializer(msg).data)


class PortalIdentityCheckViewSet(PortalMixin, viewsets.ReadOnlyModelViewSet):
    serializer_class = IdentityCheckSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return IdentityCheck.objects.none()
        return (
            IdentityCheck.objects.filter(client=self.client)
            .select_related("client", "reviewer")
            .order_by("-created_at")
        )

    @extend_schema(request={"multipart/form-data": IdentityCheckSerializer}, responses={201: IdentityCheckSerializer})
    def create(self, request):
        data = {k: request.data.get(k) for k in request.data.keys()}
        data["client"] = self.client.pk
        s = IdentityCheckSerializer(data=data, context=self.get_serializer_context())
        s.is_valid(raise_exception=True)
        d = s.validated_data
        check = create_identity_check(
            request,
            client=self.client,
            id_type=d["id_type"],
            id_number=d["id_number"],
            evidence_file=d.get("evidence_file"),
        )
        return Response(
            IdentityCheckSerializer(check, context=self.get_serializer_context()).data, status=status.HTTP_201_CREATED
        )


# Actions that are meaningful to show the client in their timeline.
TIMELINE_ACTIONS = (
    "appointment.",
    "identity_check.",
    "matter.opened",
    "matter.closed",
    "matter.archived",
    "invoice.issued",
    "invoice.paid",
    "invoice.partially_paid",
    "invoice.refunded",
    "payment.",
    "document_request.",
    "notarial_act.completed",
)


class PortalTimelineView(PortalMixin, APIView):
    """Status timeline across the client's appointments, identity checks, matters, invoices and requests."""

    @extend_schema(responses={200: dict})
    def get(self, request):
        client = client_of(request)
        refs = Q()
        pairs = [
            ("scheduling.Appointment", client.appointments.values_list("pk", flat=True)),
            ("clients.IdentityCheck", client.identity_checks.values_list("pk", flat=True)),
            ("matters.LegalMatter", client.matters.values_list("pk", flat=True)),
            ("billing.Invoice", client.invoices.values_list("pk", flat=True)),
            ("billing.Payment", Invoice.objects.filter(client=client).values_list("payments__pk", flat=True)),
            ("documents.DocumentRequest", client.document_requests.values_list("pk", flat=True)),
            ("notary.NotarialAct", client.notarial_acts.values_list("pk", flat=True)),
        ]
        for label, ids in pairs:
            ids = [str(i) for i in ids if i is not None]
            if ids:
                refs |= Q(object_type=label, object_id__in=ids)
        if not refs:
            return Response({"events": []})
        action_q = Q()
        for a in TIMELINE_ACTIONS:
            action_q |= Q(action__startswith=a)
        events = (
            AuditEvent.objects.filter(tenant=client.tenant)
            .filter(refs)
            .filter(action_q)
            .exclude(action="appointment.reminder_sent")
            .order_by("-created_at")[:200]
        )
        return Response(
            {
                "events": [
                    {
                        "at": e.created_at,
                        "action": e.action,
                        "object_type": e.object_type.split(".")[-1],
                        "object_id": e.object_id,
                        "summary": e.object_repr,
                        "status": (e.metadata or {}).get("to") or e.action.split(".")[-1],
                    }
                    for e in events
                ]
            }
        )

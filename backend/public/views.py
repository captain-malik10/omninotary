"""Unauthenticated endpoints: public service directory and appointment request form (PDF §4 screen 1)."""

from django.db import transaction
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import permissions, serializers, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Office, Tenant
from audit.services import log_event
from core.throttles import LoginRateThrottle
from clients.models import Client, ClientConsent
from documents.models import Document
from documents.services import create_document
from scheduling.models import Appointment, Service
from scheduling.serializers import PublicServiceSerializer
from scheduling.services import create_appointment

MAX_PUBLIC_FILES = 5


class PublicTenantSerializer(serializers.ModelSerializer):
    offices = serializers.SerializerMethodField()

    class Meta:
        model = Tenant
        fields = ["name", "slug", "offices"]

    def get_offices(self, obj) -> list[dict]:
        return [
            {"id": o.id, "name": o.name, "address": o.address, "timezone": o.timezone}
            for o in obj.offices.filter(is_active=True)
        ]


class AppointmentRequestSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=200)
    email = serializers.EmailField()
    phone = serializers.CharField(max_length=32, required=False, allow_blank=True, default="")
    client_type = serializers.ChoiceField(choices=Client.ClientType.choices, default=Client.ClientType.INDIVIDUAL)
    company_name = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    service = serializers.IntegerField()
    office = serializers.IntegerField(required=False, allow_null=True)
    mode = serializers.ChoiceField(choices=Appointment.Mode.choices, default=Appointment.Mode.IN_PERSON)
    start_at = serializers.DateTimeField()
    notes = serializers.CharField(required=False, allow_blank=True, default="", max_length=2000)
    consent_data_processing = serializers.BooleanField()
    files = serializers.ListField(child=serializers.FileField(), required=False, max_length=MAX_PUBLIC_FILES)

    def validate_consent_data_processing(self, value):
        if not value:
            raise serializers.ValidationError("Consent to data processing is required to submit a request.")
        return value

    def validate(self, attrs):
        if attrs["client_type"] == Client.ClientType.BUSINESS and not attrs.get("company_name"):
            raise serializers.ValidationError({"company_name": "Required for business clients."})
        return attrs


def _tenant(slug):
    return get_object_or_404(Tenant, slug=slug, is_active=True)


class PublicTenantView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    @extend_schema(responses={200: PublicTenantSerializer})
    def get(self, request, tenant_slug):
        return Response(PublicTenantSerializer(_tenant(tenant_slug)).data)


class PublicServicesView(APIView):
    """GET /api/public/{tenant_slug}/services — public service directory."""

    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    @extend_schema(responses={200: PublicServiceSerializer(many=True)})
    def get(self, request, tenant_slug):
        tenant = _tenant(tenant_slug)
        qs = Service.objects.filter(tenant=tenant, is_public=True, is_active=True).order_by("category", "name")
        category = request.query_params.get("category")
        if category:
            qs = qs.filter(category=category)
        return Response(PublicServiceSerializer(qs, many=True).data)


class PublicSlotsView(APIView):
    """GET /api/public/{tenant_slug}/slots?service=<id>&date=YYYY-MM-DD[&office=<id>] — free start times across the
    firm's notaries (Availability minus confirmed appointments). Notary identities are not exposed."""

    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    @extend_schema(responses={200: dict})
    def get(self, request, tenant_slug):
        from datetime import date as date_cls

        from accounts.models import User
        from scheduling.services import free_slots

        tenant = _tenant(tenant_slug)
        try:
            service = Service.objects.get(pk=request.query_params["service"], tenant=tenant, is_active=True)
            day = date_cls.fromisoformat(request.query_params["date"])
        except (KeyError, ValueError, Service.DoesNotExist):
            raise serializers.ValidationError({"detail": "service and date (YYYY-MM-DD) are required."})
        office = None
        if request.query_params.get("office"):
            office = Office.objects.filter(pk=request.query_params["office"], tenant=tenant).first()
        seen = {}
        for notary in User.objects.filter(tenant=tenant, role_id="notary", is_active=True):
            for s in free_slots(notary, day, service.duration_minutes, office):
                seen.setdefault(s["start_at"], {**s, "available_notaries": 0})
                seen[s["start_at"]]["available_notaries"] += 1
        return Response({"service": service.pk, "date": day.isoformat(), "slots": [seen[k] for k in sorted(seen)]})


class PublicAppointmentRequestThrottle(LoginRateThrottle):
    """Strict anonymous rate (login scope, 10/min by default), keyed by the real client IP."""


class PublicAppointmentRequestView(APIView):
    """POST /api/public/{tenant_slug}/appointment-requests — creates or links a Client by email, creates a
    *requested* Appointment and stores optional files (multipart `files`)."""

    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = [PublicAppointmentRequestThrottle]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    @extend_schema(request={"multipart/form-data": AppointmentRequestSerializer}, responses={201: dict})
    def post(self, request, tenant_slug):
        tenant = _tenant(tenant_slug)
        data = {k: request.data.get(k) for k in request.data.keys() if k != "files"}
        files = request.FILES.getlist("files")
        if files:
            data["files"] = files
        s = AppointmentRequestSerializer(data=data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        service = Service.objects.filter(pk=d["service"], tenant=tenant, is_public=True, is_active=True).first()
        if service is None:
            raise serializers.ValidationError({"service": "Unknown service."})
        office = None
        if d.get("office"):
            office = Office.objects.filter(pk=d["office"], tenant=tenant, is_active=True).first()
            if office is None:
                raise serializers.ValidationError({"office": "Unknown office."})

        with transaction.atomic():
            email = d["email"].lower()
            client = Client.objects.filter(tenant=tenant, email__iexact=email).order_by("pk").first()
            created = client is None
            if created:
                client = Client.objects.create(
                    tenant=tenant,
                    client_type=d["client_type"],
                    full_name=d["full_name"],
                    company_name=d.get("company_name", ""),
                    email=email,
                    phone=d.get("phone", ""),
                )
                log_event(request, "client.created", client, tenant=tenant, metadata={"source": "public_request"})
            from django.utils import timezone

            ClientConsent.objects.create(
                tenant=tenant,
                client=client,
                consent_type=ClientConsent.ConsentType.DATA_PROCESSING,
                granted=True,
                granted_at=timezone.now(),
                text_version="public-form-v1",
            )
            appt = create_appointment(
                request,
                tenant=tenant,
                client=client,
                service=service,
                start_at=d["start_at"],
                mode=d["mode"],
                office=office,
                notes=d.get("notes", ""),
            )
            docs = []
            for f in d.get("files") or []:
                doc, _ = create_document(
                    request,
                    tenant=tenant,
                    uploaded=f,
                    title=f.name,
                    category=Document.Category.SUPPORTING,
                    client=client,
                    appointment=appt,
                    visibility=Document.Visibility.CLIENT_VISIBLE,
                    tags=["public-request"],
                )
                docs.append(doc.pk)
        return Response(
            {
                "appointment": {
                    "id": appt.pk,
                    "status": appt.status,
                    "service": service.name,
                    "start_at": appt.start_at,
                    "end_at": appt.end_at,
                    "quoted_fee": str(appt.fee),
                },
                "client_created": created,
                "documents": docs,
                "message": "Request received. The office will confirm availability and the fee. "
                "Create a portal account with the same email to follow its status.",
            },
            status=status.HTTP_201_CREATED,
        )

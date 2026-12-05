from django.db.models import Prefetch
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from audit.services import log_event
from core import roles
from core.mixins import TenantScopedViewSetMixin
from core.permissions import HasAnyRole, IsFirmAdmin, IsStaff

from . import services
from .models import Client, ClientConsent, IdentityCheck
from .serializers import ClientConsentSerializer, ClientSerializer, IdentityCheckSerializer, IdentityReviewSerializer


@extend_schema_view(
    list=extend_schema(summary="List clients (PDF §6 GET /api/clients)"),
    create=extend_schema(summary="Create a client (PDF §6 POST /api/clients)"),
)
class ClientViewSet(TenantScopedViewSetMixin, viewsets.ModelViewSet):
    """GET/POST /api/clients — intake & profiles (staff). Clients see only their own profile."""

    queryset = Client.objects.prefetch_related(
        "consents",
        "matters",
        Prefetch(
            "identity_checks", queryset=IdentityCheck.objects.order_by("-created_at", "-id"), to_attr="checks_desc"
        ),
    ).order_by("full_name")
    serializer_class = ClientSerializer
    client_lookup = "portal_user"
    action_permissions = {
        "list": [HasAnyRole(*roles.STAFF_ROLES, roles.CLIENT)],
        "retrieve": [HasAnyRole(*roles.STAFF_ROLES, roles.CLIENT)],
        "destroy": [IsFirmAdmin],
        "*": [IsStaff],
    }
    filterset_fields = ["client_type", "identification_status"]
    search_fields = ["full_name", "company_name", "email", "phone"]
    ordering_fields = ["full_name", "created_at"]

    def perform_create(self, serializer):
        instance = serializer.save(tenant=self.get_request_tenant(), created_by=self.request.user)
        log_event(self.request, "client.created", instance)

    def perform_destroy(self, instance):
        from core.exceptions import WorkflowError

        if instance.appointments.exists() or instance.matters.exists() or instance.invoices.exists():
            raise WorkflowError("client_in_use", "Client has appointments, matters or invoices and cannot be deleted.")
        super().perform_destroy(instance)


class ClientConsentViewSet(TenantScopedViewSetMixin, viewsets.ModelViewSet):
    queryset = ClientConsent.objects.select_related("client")
    serializer_class = ClientConsentSerializer
    permission_classes = [IsStaff]
    filterset_fields = ["client", "consent_type", "granted"]
    audit_prefix = "consent"


class IdentityCheckViewSet(
    TenantScopedViewSetMixin,
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Identity verification workflow. Upload evidence (staff or the client), then
    POST /api/identity-checks/{id}/review {decision: verify|reject|simulate}."""

    queryset = IdentityCheck.objects.select_related("client", "reviewer", "evidence_document")
    serializer_class = IdentityCheckSerializer
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    client_lookup = "client__portal_user"
    action_permissions = {
        "review": [HasAnyRole(*roles.NOTARY_ROLES)],
        "*": [HasAnyRole(*roles.STAFF_ROLES, roles.CLIENT)],
    }
    filterset_fields = ["client", "status", "method", "id_type"]
    ordering_fields = ["created_at", "expires_at"]

    def list(self, request, *args, **kwargs):
        services.expire_stale_checks(tenant=request.user.tenant if request.user.tenant_id else None)
        return super().list(request, *args, **kwargs)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        client = d["client"]
        if request.user.role_id == roles.CLIENT and client.portal_user_id != request.user.pk:
            from rest_framework.exceptions import PermissionDenied

            raise PermissionDenied("Clients can only submit their own identity evidence.")
        check = services.create_identity_check(
            request,
            client=client,
            id_type=d["id_type"],
            id_number=d["id_number"],
            evidence_document=d.get("evidence_document"),
            evidence_file=d.get("evidence_file"),
        )
        return Response(self.get_serializer(check).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        summary="Review an identity check: verify / reject / simulate (PDF §6)",
        request=IdentityReviewSerializer,
        responses={200: IdentityCheckSerializer},
    )
    @action(detail=True, methods=["post"])
    def review(self, request, pk=None):
        check = self.get_object()
        s = IdentityReviewSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        check = services.review_identity_check(request, check, **s.validated_data)
        return Response(self.get_serializer(check).data)

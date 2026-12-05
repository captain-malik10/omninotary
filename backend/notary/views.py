import django_filters
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from audit.services import log_event
from core import roles
from core.exceptions import WorkflowError
from core.mixins import TenantScopedViewSetMixin
from core.permissions import HasAnyRole, IsStaff

from . import services
from .models import NotarialAct, NotaryJournalEntry, SignatureRecord
from .serializers import (
    CorrectionSerializer,
    NotarialActSerializer,
    NotaryJournalEntrySerializer,
    SignatureRecordSerializer,
)


@extend_schema_view(
    list=extend_schema(summary="List notarial acts (PDF §6)"),
    create=extend_schema(summary="Create a notarial act (PDF §6)"),
)
class NotarialActViewSet(TenantScopedViewSetMixin, viewsets.ModelViewSet):
    """GET/POST /api/notarial-acts, POST /api/notarial-acts/{id}/complete, /corrections, /start, /cancel."""

    queryset = NotarialAct.objects.select_related("client", "notary", "service", "appointment").prefetch_related(
        "evidence", "journal_entries"
    )
    serializer_class = NotarialActSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]
    action_permissions = {"list": [IsStaff], "retrieve": [IsStaff], "*": [HasAnyRole(*roles.NOTARY_ROLES)]}
    filterset_fields = {
        "status": ["exact"],
        "act_type": ["exact"],
        "notary": ["exact"],
        "client": ["exact"],
        "completed_at": ["gte", "lte"],
    }
    search_fields = ["client__full_name", "location", "outcome"]
    ordering_fields = ["created_at", "completed_at"]
    audit_prefix = "notarial_act"

    def perform_create(self, serializer):
        notary = serializer.validated_data.get("notary")
        if notary is None:
            if self.request.user.role_id != roles.NOTARY:
                raise ValidationError({"notary": "Assign a notary."})
            serializer.validated_data["notary"] = self.request.user
        super().perform_create(serializer)

    def perform_update(self, serializer):
        if serializer.instance.status in (NotarialAct.Status.COMPLETED, NotarialAct.Status.CANCELLED):
            raise WorkflowError("act_locked", "Completed or cancelled acts cannot be edited; record a correction.")
        # The assigned notary is read-only after creation; only a firm admin may reassign it, and that is audited (D75).
        new_notary = serializer.validated_data.get("notary")
        previous = serializer.instance.notary_id
        if new_notary is not None and new_notary.pk != previous:
            if self.request.user.role_id not in (roles.FIRM_ADMIN, roles.PLATFORM_ADMIN):
                raise PermissionDenied("Only a firm administrator can reassign the notary of an act.")
            super().perform_update(serializer)
            log_event(
                self.request,
                "notarial_act.notary_reassigned",
                serializer.instance,
                metadata={"from": previous, "to": new_notary.pk},
            )
            return
        super().perform_update(serializer)

    @extend_schema(
        summary="Complete an act — 409 lists every missing item (PDF §6)",
        request=None,
        responses={200: NotarialActSerializer},
    )
    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        act, entry = services.complete_act(request, self.get_object())
        data = self.get_serializer(act).data
        data["journal_entry"] = NotaryJournalEntrySerializer(entry).data
        return Response(data)

    @extend_schema(request=None, responses={200: NotarialActSerializer})
    @action(detail=True, methods=["post"])
    def start(self, request, pk=None):
        return Response(
            self.get_serializer(
                services.set_act_status(request, self.get_object(), NotarialAct.Status.IN_PROGRESS)
            ).data
        )

    @extend_schema(request=None, responses={200: NotarialActSerializer})
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        return Response(
            self.get_serializer(services.set_act_status(request, self.get_object(), NotarialAct.Status.CANCELLED)).data
        )

    @extend_schema(request=CorrectionSerializer, responses={201: NotaryJournalEntrySerializer})
    @action(detail=True, methods=["post"])
    def corrections(self, request, pk=None):
        s = CorrectionSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        entry = services.record_correction(
            request, self.get_object(), s.validated_data["reason"], s.validated_data["changes"]
        )
        return Response(NotaryJournalEntrySerializer(entry).data, status=status.HTTP_201_CREATED)


class JournalEntryFilter(django_filters.FilterSet):
    date_from = django_filters.IsoDateTimeFilter(field_name="recorded_at", lookup_expr="gte")
    date_to = django_filters.IsoDateTimeFilter(field_name="recorded_at", lookup_expr="lte")
    notary = django_filters.NumberFilter(field_name="act__notary")
    act_type = django_filters.CharFilter(field_name="act__act_type")
    reference = django_filters.CharFilter(field_name="reference", lookup_expr="icontains")

    class Meta:
        model = NotaryJournalEntry
        fields = ["act", "entry_type", "reference", "notary", "act_type", "date_from", "date_to"]


class NotaryJournalEntryViewSet(TenantScopedViewSetMixin, viewsets.ReadOnlyModelViewSet):
    """Read-only, append-only notary journal (corrections via /api/notarial-acts/{id}/corrections)."""

    queryset = NotaryJournalEntry.objects.select_related("act", "recorded_by", "supersedes")
    serializer_class = NotaryJournalEntrySerializer
    permission_classes = [HasAnyRole(*roles.NOTARY_ROLES)]
    filterset_class = JournalEntryFilter
    search_fields = ["reference"]
    ordering_fields = ["sequence_number", "recorded_at"]


class SignatureRecordViewSet(
    TenantScopedViewSetMixin,
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    queryset = SignatureRecord.objects.select_related("act", "document", "signer_user")
    serializer_class = SignatureRecordSerializer
    action_permissions = {"list": [IsStaff], "retrieve": [IsStaff], "*": [HasAnyRole(*roles.NOTARY_ROLES)]}
    filterset_fields = ["act", "document", "signature_type", "is_demo", "legally_compliant"]
    audit_prefix = "signature_record"

    def perform_create(self, serializer):
        act = serializer.validated_data.get("act")
        if act is not None and self.request.user.role_id == roles.NOTARY and act.notary_id != self.request.user.pk:
            raise PermissionDenied("Only the act's notary can record signatures for it.")
        super().perform_create(serializer)

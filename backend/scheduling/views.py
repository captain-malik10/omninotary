from datetime import date as date_cls

from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from accounts.models import Office, User
from audit.services import log_event
from core import roles
from core.mixins import TenantScopedViewSetMixin
from core.permissions import HasAnyRole, IsFirmAdmin, IsStaff

from . import services
from .models import Appointment, Availability, Service
from .serializers import (
    AppointmentCreateSerializer,
    AppointmentPatchSerializer,
    AppointmentSerializer,
    AvailabilitySerializer,
    ServiceSerializer,
)


class ServiceViewSet(TenantScopedViewSetMixin, viewsets.ModelViewSet):
    """Service catalog (affidavits, acknowledgments, certified copies, witnessing, local types). Firm admin manages."""

    queryset = Service.objects.all()
    serializer_class = ServiceSerializer
    action_permissions = {
        "list": [HasAnyRole(*roles.STAFF_ROLES, roles.CLIENT)],
        "retrieve": [HasAnyRole(*roles.STAFF_ROLES, roles.CLIENT)],
        "*": [IsFirmAdmin],
    }
    filterset_fields = ["category", "is_public", "is_active"]
    search_fields = ["name", "description"]

    def filter_for_client(self, qs):
        return qs.filter(is_active=True, is_public=True)


class AvailabilityViewSet(TenantScopedViewSetMixin, viewsets.ModelViewSet):
    queryset = Availability.objects.select_related("notary", "office")
    serializer_class = AvailabilitySerializer
    action_permissions = {"list": [IsStaff], "retrieve": [IsStaff], "*": [HasAnyRole(*roles.NOTARY_ROLES)]}
    filterset_fields = ["notary", "office", "weekday"]

    def _check_owner(self, notary):
        user = self.request.user
        if user.role_id == roles.NOTARY and notary.pk != user.pk:
            raise PermissionDenied("Notaries can only manage their own availability.")

    def perform_create(self, serializer):
        self._check_owner(serializer.validated_data["notary"])
        super().perform_create(serializer)

    def perform_update(self, serializer):
        self._check_owner(serializer.validated_data.get("notary", serializer.instance.notary))
        super().perform_update(serializer)

    def perform_destroy(self, instance):
        self._check_owner(instance.notary)
        super().perform_destroy(instance)


@extend_schema_view(list=extend_schema(summary="List appointments (PDF §6 GET /api/appointments)"))
class AppointmentViewSet(
    TenantScopedViewSetMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet
):
    """GET/POST /api/appointments, PATCH /api/appointments/{id} (transitions via service layer)."""

    queryset = Appointment.objects.select_related("client", "service", "notary", "office")
    serializer_class = AppointmentSerializer
    client_lookup = "client__portal_user"
    action_permissions = {"*": [HasAnyRole(*roles.STAFF_ROLES, roles.CLIENT)]}
    filterset_fields = {
        "status": ["exact", "in"],
        "notary": ["exact"],
        "client": ["exact"],
        "service": ["exact"],
        "office": ["exact"],
        "mode": ["exact"],
        "start_at": ["gte", "lte", "date"],
    }
    search_fields = ["client__full_name", "client__company_name", "service__name"]
    ordering_fields = ["start_at", "created_at", "status"]

    @extend_schema(
        summary="Request an appointment (PDF §6 POST /api/appointments)",
        request=AppointmentCreateSerializer,
        responses={201: AppointmentSerializer},
    )
    def create(self, request, *args, **kwargs):
        s = AppointmentCreateSerializer(data=request.data, context=self.get_serializer_context())
        s.is_valid(raise_exception=True)
        d = s.validated_data
        tenant = self.get_request_tenant()
        if request.user.role_id == roles.CLIENT:
            client = getattr(request.user, "client_profile", None)
            if client is None:
                raise PermissionDenied("No client profile is linked to this account.")
            d.pop("notary", None)
        else:
            client = d.get("client")
            if client is None:
                raise ValidationError({"client": "This field is required."})
        appt = services.create_appointment(
            request,
            tenant=tenant,
            client=client,
            service=d["service"],
            start_at=d["start_at"],
            mode=d["mode"],
            office=d.get("office"),
            notes=d.get("notes", ""),
            notary=d.get("notary"),
        )
        return Response(AppointmentSerializer(appt).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        summary="Transition or edit an appointment (PDF §6 PATCH /api/appointments/{id})",
        request=AppointmentPatchSerializer,
        responses={200: AppointmentSerializer},
    )
    def partial_update(self, request, *args, **kwargs):
        appt = self.get_object()
        s = AppointmentPatchSerializer(data=request.data, context=self.get_serializer_context())
        s.is_valid(raise_exception=True)
        d = dict(s.validated_data)
        act = d.pop("action", None)
        target = d.pop("status", None)
        if act is None and target is not None and target != appt.status:
            act = services.STATUS_TO_ACTION.get(target)
            if act is None:
                raise ValidationError({"status": "Unsupported target status."})
        if act:
            appt = services.apply_transition(request, appt, act, d)
            return Response(AppointmentSerializer(appt).data)
        # Plain edits (no status change): staff only, notes/fee/office/notary while not finalised.
        if request.user.role_id == roles.CLIENT:
            raise PermissionDenied("Clients may only cancel their appointments.")
        if appt.status in (Appointment.Status.COMPLETED, Appointment.Status.CANCELLED, Appointment.Status.REJECTED):
            from core.exceptions import WorkflowError

            raise WorkflowError("invalid_transition", f"Appointment is {appt.status} and can no longer be edited.")
        if any(k in d for k in ("start_at", "end_at")):
            raise ValidationError({"start_at": "Use action=reschedule (or confirm) to change times."})
        if appt.status in Appointment.BLOCKING_STATUSES and "notary" in d and d["notary"] != appt.notary:
            raise ValidationError({"notary": "Use action=reschedule to change the notary of a confirmed appointment."})
        changed = []
        for f in ("notes", "fee", "office", "notary", "status_reason"):
            if f in d:
                setattr(appt, f, d[f])
                changed.append(f)
        appt.save()
        log_event(request, "appointment.updated", appt, metadata={"fields": changed})
        return Response(AppointmentSerializer(appt).data)

    @extend_schema(
        parameters=[
            OpenApiParameter("notary", int),
            OpenApiParameter("service", int),
            OpenApiParameter("date", str),
            OpenApiParameter("office", int),
        ]
    )
    @action(detail=False, methods=["get"])
    def slots(self, request):
        """Free start times for a notary on a date, based on Availability minus confirmed appointments."""
        tenant = self.get_request_tenant()
        try:
            notary = User.objects.get(pk=request.query_params["notary"], tenant=tenant, role_id=roles.NOTARY)
            service = Service.objects.get(pk=request.query_params["service"], tenant=tenant)
            day = date_cls.fromisoformat(request.query_params["date"])
        except (KeyError, ValueError, User.DoesNotExist, Service.DoesNotExist):
            raise ValidationError({"detail": "notary, service and date (YYYY-MM-DD) of this firm are required."})
        office = None
        if request.query_params.get("office"):
            office = Office.objects.filter(pk=request.query_params["office"], tenant=tenant).first()
        return Response({"slots": services.free_slots(notary, day, service.duration_minutes, office)})

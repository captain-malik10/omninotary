import csv

from django.http import HttpResponse
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action

from core import roles
from core.permissions import HasAnyRole

from .filters import AuditEventFilter
from .models import AuditEvent
from .serializers import AuditEventSerializer
from .services import log_event


class AuditEventViewSet(viewsets.ReadOnlyModelViewSet):
    """Read-only audit log. firm_admin → own tenant; platform_admin → all tenants (optional ?tenant=<id>)."""

    serializer_class = AuditEventSerializer
    permission_classes = [HasAnyRole(roles.FIRM_ADMIN)]
    filterset_class = AuditEventFilter
    search_fields = ["action", "object_repr", "actor_email"]
    ordering_fields = ["created_at", "action"]

    def get_queryset(self):
        qs = AuditEvent.objects.select_related("actor")
        if getattr(self, "swagger_fake_view", False):
            return qs.none()
        user = self.request.user
        if user.role_id == roles.PLATFORM_ADMIN:
            tenant = self.request.query_params.get("tenant")
            return qs.filter(tenant_id=tenant) if tenant else qs
        return qs.filter(tenant_id=user.tenant_id)

    @action(detail=False, methods=["get"], url_path="export")
    def export(self, request):
        """CSV export of the filtered audit events (A8: basic operational report)."""
        qs = self.filter_queryset(self.get_queryset())[:50000]
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="audit-events-{timezone.now():%Y%m%d-%H%M%S}.csv"'
        writer = csv.writer(response)
        writer.writerow(
            [
                "id",
                "created_at",
                "tenant_id",
                "actor_email",
                "actor_role",
                "action",
                "object_type",
                "object_id",
                "object_repr",
                "ip_address",
            ]
        )
        for e in qs:
            writer.writerow(
                [
                    e.id,
                    e.created_at.isoformat(),
                    e.tenant_id,
                    e.actor_email,
                    e.actor_role,
                    e.action,
                    e.object_type,
                    e.object_id,
                    e.object_repr,
                    e.ip_address,
                ]
            )
        log_event(request, "audit.exported", metadata={"filters": request.query_params.dict()})
        return response

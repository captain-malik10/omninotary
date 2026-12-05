import csv

from django.http import HttpResponse
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from audit.services import log_event
from core import roles
from core.permissions import IsStaff

from . import services


class ReportQuerySerializer(serializers.Serializer):
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)
    tenant = serializers.IntegerField(required=False)

    def validate(self, attrs):
        if attrs.get("date_from") and attrs.get("date_to") and attrs["date_from"] > attrs["date_to"]:
            raise serializers.ValidationError({"date_from": "Must be before date_to."})
        return attrs


def _params(request):
    s = ReportQuerySerializer(data=request.query_params)
    s.is_valid(raise_exception=True)
    d = s.validated_data
    tenant_id = d.get("tenant") if request.user.role_id == roles.PLATFORM_ADMIN else request.user.tenant_id
    return tenant_id, d.get("date_from"), d.get("date_to")


PARAMS = [OpenApiParameter("date_from", str, description="YYYY-MM-DD"),
          OpenApiParameter("date_to", str, description="YYYY-MM-DD"),
          OpenApiParameter("tenant", int, description="platform_admin only")]


class OverviewView(APIView):
    """GET /api/reports/overview — appointments, pending verifications, matters, revenue, overdue tasks,
    notarial volume, staff workload, alerts."""

    permission_classes = [IsStaff]

    @extend_schema(summary="Dashboard overview (PDF §6 GET /api/reports/overview)", parameters=PARAMS, responses={200: dict})
    def get(self, request):
        tenant_id, date_from, date_to = _params(request)
        return Response(services.overview(tenant_id, date_from, date_to,
                                         include_revenue=services.can_see_revenue(request.user)))


class ExportView(APIView):
    """GET /api/reports/export — CSV of the overview metrics."""

    permission_classes = [IsStaff]

    @extend_schema(parameters=PARAMS, responses={(200, "text/csv"): str})
    def get(self, request):
        tenant_id, date_from, date_to = _params(request)
        data = services.overview(tenant_id, date_from, date_to,
                                 include_revenue=services.can_see_revenue(request.user))
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="operational-report-{timezone.now():%Y%m%d}.csv"'
        writer = csv.writer(response)
        writer.writerow(["section", "metric", "value"])
        writer.writerows(services.export_rows(data))
        log_event(request, "report.exported", metadata={"date_from": str(date_from), "date_to": str(date_to)})
        return response

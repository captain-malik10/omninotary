from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from core import roles
from core.mixins import TenantScopedViewSetMixin
from core.permissions import HasAnyRole, IsFirmAdmin

from . import services
from .models import Invoice, Payment
from .serializers import (
    InvoiceLinesUpdateSerializer,
    InvoiceSerializer,
    InvoiceWriteSerializer,
    PaymentSerializer,
    PaySerializer,
    RefundSerializer,
    VoidSerializer,
)


@extend_schema_view(list=extend_schema(summary="List invoices (PDF §6 GET /api/invoices)"))
class InvoiceViewSet(
    TenantScopedViewSetMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet
):
    """GET/POST /api/invoices; PATCH (draft lines); issue, pay (test mode), refund, void."""

    queryset = Invoice.objects.select_related("client").prefetch_related("lines", "payments")
    serializer_class = InvoiceSerializer
    client_lookup = "client__portal_user"
    action_permissions = {
        "list": [HasAnyRole(*roles.BILLING_ROLES, roles.CLIENT)],
        "retrieve": [HasAnyRole(*roles.BILLING_ROLES, roles.CLIENT)],
        "pay": [HasAnyRole(*roles.BILLING_ROLES, roles.CLIENT)],
        "refund": [IsFirmAdmin],
        "void": [HasAnyRole(roles.FIRM_ADMIN, roles.LAWYER)],
        "*": [HasAnyRole(*roles.BILLING_ROLES)],
    }
    filterset_fields = {
        "status": ["exact", "in"],
        "client": ["exact"],
        "matter": ["exact"],
        "appointment": ["exact"],
        "issued_at": ["gte", "lte"],
        "due_date": ["lt", "gte", "lte"],
    }
    search_fields = ["invoice_number", "client__full_name", "client__company_name"]
    ordering_fields = ["created_at", "issued_at", "total", "due_date"]

    def filter_for_client(self, qs):
        return qs.filter(client__portal_user=self.request.user).exclude(status=Invoice.Status.DRAFT)

    @extend_schema(
        summary="Create an invoice from services (PDF §6 POST /api/invoices)",
        request=InvoiceWriteSerializer,
        responses={201: InvoiceSerializer},
    )
    def create(self, request, *args, **kwargs):
        ctx = self.get_serializer_context()
        s = InvoiceWriteSerializer(data=request.data, context=ctx)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        invoice = services.create_invoice(
            request,
            tenant=self.get_request_tenant(),
            client=d["client"],
            lines=d.get("lines"),
            matter=d.get("matter"),
            appointment=d.get("appointment"),
            due_date=d.get("due_date"),
            currency=d.get("currency"),
            notes=d.get("notes", ""),
        )
        return Response(InvoiceSerializer(invoice).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=InvoiceLinesUpdateSerializer, responses={200: InvoiceSerializer})
    def partial_update(self, request, *args, **kwargs):
        invoice = self.get_object()
        s = InvoiceLinesUpdateSerializer(data=request.data, context=self.get_serializer_context())
        s.is_valid(raise_exception=True)
        for f in ("due_date", "notes"):
            if f in s.validated_data:
                setattr(invoice, f, s.validated_data[f])
        invoice.save()
        invoice = services.replace_lines(request, invoice, s.validated_data["lines"])
        return Response(InvoiceSerializer(invoice).data)

    @extend_schema(request=None, responses={200: InvoiceSerializer})
    @action(detail=True, methods=["post"])
    def issue(self, request, pk=None):
        return Response(InvoiceSerializer(services.issue_invoice(request, self.get_object())).data)

    @extend_schema(request=PaySerializer, responses={201: PaymentSerializer})
    @action(detail=True, methods=["post"])
    def pay(self, request, pk=None):
        """Pay in TEST MODE through the demo payment adapter (no funds move)."""
        s = PaySerializer(data=request.data)
        s.is_valid(raise_exception=True)
        payment = services.pay_invoice(
            request, self.get_object(), s.validated_data.get("amount"), s.validated_data["method"]
        )
        return Response(PaymentSerializer(payment).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=RefundSerializer, responses={201: PaymentSerializer})
    @action(detail=True, methods=["post"])
    def refund(self, request, pk=None):
        s = RefundSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        payment = services.refund_invoice(
            request, self.get_object(), s.validated_data.get("amount"), s.validated_data["reason"]
        )
        return Response(PaymentSerializer(payment).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=VoidSerializer, responses={200: InvoiceSerializer})
    @action(detail=True, methods=["post"])
    def void(self, request, pk=None):
        s = VoidSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        return Response(
            InvoiceSerializer(services.void_invoice(request, self.get_object(), s.validated_data["reason"])).data
        )


class PaymentViewSet(TenantScopedViewSetMixin, viewsets.ReadOnlyModelViewSet):
    queryset = Payment.objects.select_related("invoice")
    serializer_class = PaymentSerializer
    permission_classes = [HasAnyRole(*roles.BILLING_ROLES, roles.CLIENT)]
    client_lookup = "invoice__client__portal_user"
    filterset_fields = ["invoice", "kind", "status", "method", "is_test_mode"]
    ordering_fields = ["created_at", "amount"]

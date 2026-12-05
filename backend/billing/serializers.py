from decimal import Decimal

from rest_framework import serializers

from clients.models import Client
from matters.models import LegalMatter
from scheduling.models import Appointment, Service

from .models import Invoice, InvoiceLine, Payment


class InvoiceLineSerializer(serializers.ModelSerializer):
    class Meta:
        model = InvoiceLine
        fields = [
            "id",
            "service",
            "description",
            "quantity",
            "unit_price",
            "discount_percent",
            "tax_rate",
            "line_total",
        ]
        read_only_fields = fields


class InvoiceLineInputSerializer(serializers.Serializer):
    service = serializers.PrimaryKeyRelatedField(queryset=Service.objects.all(), required=False, allow_null=True)
    description = serializers.CharField(max_length=255, required=False, allow_blank=True)
    quantity = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0.01"), default=1)
    unit_price = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0"), required=False, allow_null=True
    )
    discount_percent = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=Decimal("0"), max_value=Decimal("100"), default=0
    )
    tax_rate = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        min_value=Decimal("0"),
        max_value=Decimal("100"),
        required=False,
        allow_null=True,
    )

    def validate_service(self, value):
        # Nested serializers only see the root context at validation time → tenant check here.
        tenant = self.root.context.get("tenant") if self.root else None
        if value is not None and tenant is not None and value.tenant_id != tenant.pk:
            raise serializers.ValidationError("Invalid service.")
        return value


class PaymentSerializer(serializers.ModelSerializer):
    invoice_number = serializers.CharField(source="invoice.invoice_number", read_only=True)

    class Meta:
        model = Payment
        fields = [
            "id",
            "tenant",
            "invoice",
            "invoice_number",
            "kind",
            "amount",
            "method",
            "status",
            "provider",
            "reference",
            "receipt_number",
            "receipt_document",
            "refund_of",
            "is_test_mode",
            "note",
            "recorded_by",
            "paid_at",
            "created_at",
        ]
        read_only_fields = fields


class InvoiceSerializer(serializers.ModelSerializer):
    lines = InvoiceLineSerializer(many=True, read_only=True)
    payments = PaymentSerializer(many=True, read_only=True)
    client_name = serializers.CharField(source="client.display_name", read_only=True)
    balance_due = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = Invoice
        fields = [
            "id",
            "tenant",
            "invoice_number",
            "client",
            "client_name",
            "matter",
            "appointment",
            "status",
            "currency",
            "subtotal",
            "discount_total",
            "tax_total",
            "total",
            "amount_paid",
            "balance_due",
            "due_date",
            "issued_at",
            "paid_at",
            "notes",
            "lines",
            "payments",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class InvoiceWriteSerializer(serializers.Serializer):
    client = serializers.PrimaryKeyRelatedField(queryset=Client.objects.all())
    matter = serializers.PrimaryKeyRelatedField(queryset=LegalMatter.objects.all(), required=False, allow_null=True)
    appointment = serializers.PrimaryKeyRelatedField(
        queryset=Appointment.objects.all(), required=False, allow_null=True
    )
    due_date = serializers.DateField(required=False, allow_null=True)
    currency = serializers.CharField(max_length=3, required=False)
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    lines = InvoiceLineInputSerializer(many=True, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        tenant = self.context.get("tenant")
        if tenant is not None:
            for name, model in (("client", Client), ("matter", LegalMatter), ("appointment", Appointment)):
                self.fields[name].queryset = model.objects.filter(tenant=tenant)


class InvoiceLinesUpdateSerializer(serializers.Serializer):
    lines = InvoiceLineInputSerializer(many=True)
    due_date = serializers.DateField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True)


class PaySerializer(serializers.Serializer):
    amount = serializers.DecimalField(
        max_digits=12, decimal_places=2, required=False, allow_null=True, min_value=Decimal("0.01")
    )
    method = serializers.ChoiceField(choices=Payment.Method.choices, default=Payment.Method.CARD_DEMO)


class RefundSerializer(serializers.Serializer):
    amount = serializers.DecimalField(
        max_digits=12, decimal_places=2, required=False, allow_null=True, min_value=Decimal("0.01")
    )
    reason = serializers.CharField()


class VoidSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, default="")

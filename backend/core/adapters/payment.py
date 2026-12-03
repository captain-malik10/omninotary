import uuid

from .base import AdapterResult, PaymentAdapter


class DemoPaymentAdapter(PaymentAdapter):
    """Test-mode payment gateway. Always succeeds; no money moves."""

    def charge(self, *, amount, currency, reference):
        return AdapterResult(
            success=True,
            reference=f"DEMO-PAY-{uuid.uuid4().hex[:10].upper()}",
            message="Test-mode payment (no funds moved).",
            data={"amount": str(amount), "currency": currency, "invoice_reference": reference},
        )

    def refund(self, *, amount, currency, original_reference):
        return AdapterResult(
            success=True,
            reference=f"DEMO-RFD-{uuid.uuid4().hex[:10].upper()}",
            message="Test-mode refund (no funds moved).",
            data={"amount": str(amount), "currency": currency, "original_reference": original_reference},
        )


def get_payment_adapter() -> PaymentAdapter:
    return DemoPaymentAdapter()

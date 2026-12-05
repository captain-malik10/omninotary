from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from audit.services import log_event
from comms.models import Notification
from comms.services import notify_client
from core.adapters.payment import get_payment_adapter
from core.exceptions import WorkflowError
from core.models import ReferenceSequence

from .models import Invoice, InvoiceLine, Payment

CENT = Decimal("0.01")
HUNDRED = Decimal("100")
IS = Invoice.Status


def money(value):
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def line_amounts(quantity, unit_price, discount_percent, tax_rate):
    """Server-side computation (never trust client totals). Returns (gross, discount, tax, line_total)."""
    gross = money(Decimal(quantity) * Decimal(unit_price))
    discount = money(gross * Decimal(discount_percent) / HUNDRED)
    tax = money((gross - discount) * Decimal(tax_rate) / HUNDRED)
    return gross, discount, tax, gross - discount + tax


def recalculate(invoice):
    subtotal = discount_total = tax_total = Decimal("0")
    for line in invoice.lines.all():
        gross, discount, tax, total = line_amounts(line.quantity, line.unit_price, line.discount_percent, line.tax_rate)
        if line.line_total != total:
            line.line_total = total
            line.save(update_fields=["line_total", "updated_at"])
        subtotal += gross
        discount_total += discount
        tax_total += tax
    invoice.subtotal = money(subtotal)
    invoice.discount_total = money(discount_total)
    invoice.tax_total = money(tax_total)
    invoice.total = money(subtotal - discount_total + tax_total)
    invoice.save(update_fields=["subtotal", "discount_total", "tax_total", "total", "updated_at"])
    return invoice


def _build_lines(invoice, lines, appointment=None):
    """lines: [{service?, description?, quantity, unit_price?, discount_percent?, tax_rate?}]"""
    built = []
    if appointment is not None and not lines:
        svc = appointment.service
        lines = [
            {
                "service": svc,
                "description": f"{svc.name} ({timezone.localtime(appointment.start_at):%Y-%m-%d})",
                "quantity": Decimal("1"),
                "unit_price": appointment.fee if appointment.fee is not None else svc.base_price,
                "tax_rate": svc.tax_rate,
            }
        ]
    if not lines:
        raise ValidationError({"lines": "At least one line (or an appointment) is required."})
    for raw in lines:
        svc = raw.get("service")
        description = raw.get("description") or (svc.name if svc else "")
        if not description:
            raise ValidationError({"lines": "Each line needs a description or a service."})
        unit_price = raw.get("unit_price")
        if unit_price is None:
            if svc is None:
                raise ValidationError({"lines": "unit_price is required for lines without a service."})
            unit_price = svc.base_price
        tax_rate = raw.get("tax_rate")
        if tax_rate is None:
            tax_rate = (
                svc.tax_rate
                if svc
                else Decimal(str((invoice.tenant.jurisdiction_settings or {}).get("default_tax_rate", 0)))
            )
        built.append(
            InvoiceLine(
                tenant=invoice.tenant,
                invoice=invoice,
                service=svc,
                description=description[:255],
                quantity=raw.get("quantity") or Decimal("1"),
                unit_price=unit_price,
                discount_percent=raw.get("discount_percent") or Decimal("0"),
                tax_rate=tax_rate,
            )
        )
    InvoiceLine.objects.bulk_create(built)


@transaction.atomic
def create_invoice(
    request, *, tenant, client, lines=None, matter=None, appointment=None, due_date=None, currency=None, notes=""
):
    for obj, name in ((matter, "matter"), (appointment, "appointment")):
        if obj is not None and obj.client_id != client.pk:
            raise ValidationError({name: f"The {name} belongs to another client."})
    invoice = Invoice.objects.create(
        tenant=tenant,
        client=client,
        matter=matter,
        appointment=appointment,
        due_date=due_date,
        notes=notes,
        currency=currency or (tenant.jurisdiction_settings or {}).get("currency", "USD"),
        invoice_number=ReferenceSequence.next_reference(tenant, "INV"),
        created_by=request.user,
    )
    _build_lines(invoice, lines or [], appointment)
    recalculate(invoice)
    log_event(request, "invoice.created", invoice, metadata={"total": str(invoice.total)})
    return invoice


@transaction.atomic
def replace_lines(request, invoice, lines):
    if invoice.status != IS.DRAFT:
        raise WorkflowError("invoice_locked", "Only draft invoices can be edited.")
    invoice.lines.all().delete()
    _build_lines(invoice, lines)
    recalculate(invoice)
    log_event(request, "invoice.updated", invoice, metadata={"total": str(invoice.total)})
    return invoice


@transaction.atomic
def issue_invoice(request, invoice):
    invoice = Invoice.objects.select_for_update().get(pk=invoice.pk)
    if invoice.status != IS.DRAFT:
        raise WorkflowError("invalid_transition", f"Invoice is {invoice.status}; only drafts can be issued.")
    if invoice.total <= 0:
        raise WorkflowError("invalid_amount", "Cannot issue an invoice with a zero total.")
    invoice.status = IS.ISSUED
    invoice.issued_at = timezone.now()
    invoice.save(update_fields=["status", "issued_at", "updated_at"])
    log_event(request, "invoice.issued", invoice)
    notify_client(
        invoice.client,
        type=Notification.Type.INVOICE,
        title=f"Invoice {invoice.invoice_number}",
        body=f"{invoice.currency} {invoice.total} due {invoice.due_date or 'on receipt'}",
        link="/portal/invoices",
    )
    return invoice


def _status_from_paid(invoice, had_refund=False):
    if invoice.amount_paid <= 0:
        return IS.REFUNDED if had_refund else IS.ISSUED
    if invoice.amount_paid >= invoice.total:
        return IS.PAID
    return IS.PARTIALLY_PAID


def _receipt_pdf(request, payment):
    from core.pdf import render_text_pdf
    from documents.models import Document
    from documents.services import create_generated_document

    inv = payment.invoice
    lines = "\n".join(
        f"- {line.description}: {line.quantity} x {line.unit_price} "
        f"(-{line.discount_percent}% , +{line.tax_rate}% tax) = {line.line_total}"
        for line in inv.lines.all()
    )
    kind = "REFUND RECEIPT" if payment.kind == Payment.Kind.REFUND else "PAYMENT RECEIPT"
    body = (
        f"{kind}\n\nReceipt: {payment.receipt_number}\nInvoice: {inv.invoice_number}\nClient: {inv.client}\n"
        f"Amount: {inv.currency} {payment.amount}\nMethod: {payment.get_method_display()}\n"
        f"Provider: {payment.provider} (TEST MODE — no funds moved)\nReference: {payment.reference}\n\n"
        f"Invoice lines:\n{lines}\n\nSubtotal {inv.subtotal} | Discount {inv.discount_total} | "
        f"Tax {inv.tax_total} | Total {inv.total}\nPaid to date: {inv.amount_paid}"
    )
    pdf = render_text_pdf(
        f"{kind.title()} {payment.receipt_number}",
        body,
        meta_lines=[inv.tenant.name],
        watermark="DEMO — TEST MODE PAYMENT",
    )
    doc, _ = create_generated_document(
        request,
        tenant=inv.tenant,
        title=f"Receipt {payment.receipt_number}",
        pdf_bytes=pdf,
        filename=f"receipt-{payment.receipt_number}.pdf",
        category=Document.Category.INVOICE,
        client=inv.client,
        matter=inv.matter,
        visibility=Document.Visibility.CLIENT_VISIBLE,
        tags=["receipt", inv.invoice_number.lower()],
    )
    return doc


@transaction.atomic
def pay_invoice(request, invoice, amount=None, method=Payment.Method.CARD_DEMO):
    invoice = Invoice.objects.select_for_update(of=("self",)).select_related("client", "tenant").get(pk=invoice.pk)
    if invoice.status not in (IS.ISSUED, IS.PARTIALLY_PAID):
        raise WorkflowError("invalid_transition", f"Invoice is {invoice.status}; it cannot be paid.")
    balance = invoice.total - invoice.amount_paid
    amount = money(amount) if amount is not None else balance
    if amount <= 0 or amount > balance:
        raise ValidationError({"amount": f"Amount must be between 0.01 and the balance due ({balance})."})
    result = get_payment_adapter().charge(amount=amount, currency=invoice.currency, reference=invoice.invoice_number)
    now = timezone.now()
    payment = Payment.objects.create(
        tenant=invoice.tenant,
        invoice=invoice,
        kind=Payment.Kind.PAYMENT,
        amount=amount,
        method=method,
        status=Payment.Status.SUCCEEDED if result.success else Payment.Status.FAILED,
        provider=result.provider,
        reference=result.reference,
        is_test_mode=True,
        recorded_by=request.user,
        paid_at=now,
        receipt_number=ReferenceSequence.next_reference(invoice.tenant, "RCT") if result.success else "",
    )
    if not result.success:
        log_event(request, "payment.failed", payment)
        raise WorkflowError("payment_failed", result.message)
    invoice.amount_paid = money(invoice.amount_paid + amount)
    invoice.status = _status_from_paid(invoice)
    if invoice.status == IS.PAID:
        invoice.paid_at = now
    invoice.save(update_fields=["amount_paid", "status", "paid_at", "updated_at"])
    payment.receipt_document = _receipt_pdf(request, payment)
    payment.save(update_fields=["receipt_document", "updated_at"])
    log_event(
        request,
        "payment.succeeded",
        payment,
        metadata={"invoice": invoice.invoice_number, "amount": str(amount), "test_mode": True},
    )
    log_event(request, f"invoice.{invoice.status}", invoice, metadata={"amount_paid": str(invoice.amount_paid)})
    notify_client(
        invoice.client,
        type=Notification.Type.INVOICE,
        title=f"Payment received for {invoice.invoice_number}",
        body=f"{invoice.currency} {amount} (test mode). Receipt {payment.receipt_number}.",
        link="/portal/invoices",
    )
    return payment


@transaction.atomic
def refund_invoice(request, invoice, amount=None, reason=""):
    invoice = Invoice.objects.select_for_update().get(pk=invoice.pk)
    if invoice.status not in (IS.PAID, IS.PARTIALLY_PAID):
        raise WorkflowError("invalid_transition", f"Invoice is {invoice.status}; nothing to refund.")
    if not str(reason).strip():
        raise ValidationError({"reason": "A refund reason is required."})
    amount = money(amount) if amount is not None else invoice.amount_paid
    if amount <= 0 or amount > invoice.amount_paid:
        raise ValidationError({"amount": f"Refund must be between 0.01 and the amount paid ({invoice.amount_paid})."})
    original = (
        invoice.payments.filter(kind=Payment.Kind.PAYMENT, status=Payment.Status.SUCCEEDED)
        .order_by("-created_at")
        .first()
    )
    result = get_payment_adapter().refund(
        amount=amount, currency=invoice.currency, original_reference=original.reference if original else ""
    )
    payment = Payment.objects.create(
        tenant=invoice.tenant,
        invoice=invoice,
        kind=Payment.Kind.REFUND,
        amount=amount,
        method=original.method if original else Payment.Method.CARD_DEMO,
        status=Payment.Status.SUCCEEDED,
        provider=result.provider,
        reference=result.reference,
        is_test_mode=True,
        recorded_by=request.user,
        paid_at=timezone.now(),
        refund_of=original,
        note=reason[:500],
        receipt_number=ReferenceSequence.next_reference(invoice.tenant, "RCT"),
    )
    invoice.amount_paid = money(invoice.amount_paid - amount)
    invoice.status = _status_from_paid(invoice, had_refund=True)
    invoice.save(update_fields=["amount_paid", "status", "updated_at"])
    payment.receipt_document = _receipt_pdf(request, payment)
    payment.save(update_fields=["receipt_document", "updated_at"])
    log_event(
        request,
        "payment.refunded",
        payment,
        metadata={"invoice": invoice.invoice_number, "amount": str(amount), "reason": reason},
    )
    log_event(request, f"invoice.{invoice.status}", invoice)
    notify_client(
        invoice.client,
        type=Notification.Type.INVOICE,
        title=f"Refund for {invoice.invoice_number}",
        body=f"{invoice.currency} {amount} (test mode).",
        link="/portal/invoices",
    )
    return payment


@transaction.atomic
def void_invoice(request, invoice, reason=""):
    invoice = Invoice.objects.select_for_update().get(pk=invoice.pk)
    if invoice.status not in (IS.DRAFT, IS.ISSUED) or invoice.amount_paid > 0:
        raise WorkflowError("invalid_transition", "Only unpaid draft/issued invoices can be voided.")
    invoice.status = IS.VOID
    invoice.notes = (invoice.notes + f"\nVoided: {reason}").strip()
    invoice.save(update_fields=["status", "notes", "updated_at"])
    log_event(request, "invoice.void", invoice, metadata={"reason": reason})
    return invoice

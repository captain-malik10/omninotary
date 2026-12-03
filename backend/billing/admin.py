from django.contrib import admin

from .models import Invoice, InvoiceLine, Payment


class InvoiceLineInline(admin.TabularInline):
    model = InvoiceLine
    extra = 0


class PaymentInline(admin.TabularInline):
    model = Payment
    extra = 0


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ("invoice_number", "client", "status", "currency", "total", "amount_paid", "due_date")
    list_filter = ("tenant", "status")
    search_fields = ("invoice_number", "client__full_name")
    inlines = [InvoiceLineInline, PaymentInline]


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("invoice", "kind", "amount", "method", "status", "provider", "is_test_mode", "receipt_number")
    list_filter = ("tenant", "kind", "status", "is_test_mode")

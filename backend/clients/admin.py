from django.contrib import admin

from .models import Client, ClientConsent, IdentityCheck


class ClientConsentInline(admin.TabularInline):
    model = ClientConsent
    extra = 0


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    list_display = ("full_name", "company_name", "client_type", "tenant", "identification_status", "email")
    list_filter = ("tenant", "client_type", "identification_status")
    search_fields = ("full_name", "company_name", "email", "phone")
    inlines = [ClientConsentInline]


@admin.register(ClientConsent)
class ClientConsentAdmin(admin.ModelAdmin):
    list_display = ("client", "consent_type", "granted", "granted_at", "text_version")
    list_filter = ("tenant", "consent_type", "granted")


@admin.register(IdentityCheck)
class IdentityCheckAdmin(admin.ModelAdmin):
    list_display = ("client", "id_type", "id_number_masked", "status", "method", "reviewer", "expires_at")
    list_filter = ("tenant", "status", "method", "id_type")
    search_fields = ("client__full_name", "id_number_masked")

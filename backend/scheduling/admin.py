from django.contrib import admin

from .models import Appointment, Availability, Service


@admin.register(Service)
class ServiceAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "category",
        "tenant",
        "base_price",
        "tax_rate",
        "duration_minutes",
        "is_public",
        "is_active",
    )
    list_filter = ("tenant", "category", "is_public", "is_active")
    search_fields = ("name",)


@admin.register(Availability)
class AvailabilityAdmin(admin.ModelAdmin):
    list_display = ("notary", "office", "weekday", "start_time", "end_time")
    list_filter = ("tenant", "weekday")


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ("id", "client", "service", "notary", "mode", "start_at", "status", "fee")
    list_filter = ("tenant", "status", "mode")
    search_fields = ("client__full_name",)
    date_hierarchy = "start_at"

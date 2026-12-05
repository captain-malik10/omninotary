from decimal import Decimal

from django.conf import settings
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateTimeRangeField, RangeOperators
from django.db import models
from django.db.models import Func, Q

from core.models import TenantOwnedModel


class TsTzRange(Func):
    function = "TSTZRANGE"
    output_field = DateTimeRangeField()


class Service(TenantOwnedModel):
    class Category(models.TextChoices):
        AFFIDAVIT = "affidavit", "Affidavit"
        ACKNOWLEDGMENT = "acknowledgment", "Acknowledgment"
        CERTIFIED_COPY = "certified_copy", "Certified copy"
        WITNESSING = "witnessing", "Witnessing"
        LEGAL_CONSULTATION = "legal_consultation", "Legal consultation"
        OTHER = "other", "Other (configurable local service)"

    name = models.CharField(max_length=200)
    category = models.CharField(max_length=30, choices=Category.choices, default=Category.OTHER, db_index=True)
    description = models.TextField(blank=True)
    base_price = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"), help_text="Percent")
    duration_minutes = models.PositiveIntegerField(default=30)
    required_documents = models.JSONField(
        default=list, blank=True, help_text='List of required document categories, e.g. ["identity", "original_document"]'
    )
    modes = models.JSONField(default=list, blank=True, help_text='Allowed modes, e.g. ["in_person", "remote_demo"]')
    is_public = models.BooleanField(default=True, help_text="Listed in the public service directory.")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["category", "name"]
        constraints = [models.UniqueConstraint(fields=["tenant", "name"], name="uniq_service_name_per_tenant")]

    def __str__(self):
        return self.name


class Availability(TenantOwnedModel):
    class Weekday(models.IntegerChoices):
        MONDAY = 0, "Monday"
        TUESDAY = 1, "Tuesday"
        WEDNESDAY = 2, "Wednesday"
        THURSDAY = 3, "Thursday"
        FRIDAY = 4, "Friday"
        SATURDAY = 5, "Saturday"
        SUNDAY = 6, "Sunday"

    notary = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="availabilities")
    office = models.ForeignKey("accounts.Office", on_delete=models.CASCADE, related_name="availabilities")
    weekday = models.PositiveSmallIntegerField(choices=Weekday.choices)
    start_time = models.TimeField()
    end_time = models.TimeField()

    class Meta:
        ordering = ["weekday", "start_time"]
        verbose_name_plural = "availabilities"
        constraints = [
            models.CheckConstraint(condition=Q(end_time__gt=models.F("start_time")), name="availability_end_after_start"),
        ]

    def __str__(self):
        return f"{self.notary} {self.get_weekday_display()} {self.start_time}-{self.end_time}"


class Appointment(TenantOwnedModel):
    class Mode(models.TextChoices):
        IN_PERSON = "in_person", "In person"
        REMOTE_DEMO = "remote_demo", "Remote (demo — not legally valid RON)"

    class Status(models.TextChoices):
        REQUESTED = "requested", "Requested"
        CONFIRMED = "confirmed", "Confirmed"
        RESCHEDULED = "rescheduled", "Rescheduled"
        CANCELLED = "cancelled", "Cancelled"
        REJECTED = "rejected", "Rejected"
        RETURNED_FOR_EVIDENCE = "returned_for_evidence", "Returned for missing evidence"
        COMPLETED = "completed", "Completed"

    # Statuses that hold a notary's time slot (used by the exclusion constraint).
    BLOCKING_STATUSES = (Status.CONFIRMED, Status.RESCHEDULED)

    client = models.ForeignKey("clients.Client", on_delete=models.PROTECT, related_name="appointments")
    service = models.ForeignKey(Service, on_delete=models.PROTECT, related_name="appointments")
    office = models.ForeignKey("accounts.Office", on_delete=models.PROTECT, null=True, blank=True,
                               related_name="appointments")
    notary = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
                               related_name="notary_appointments")
    mode = models.CharField(max_length=20, choices=Mode.choices, default=Mode.IN_PERSON)
    start_at = models.DateTimeField(db_index=True)
    end_at = models.DateTimeField()
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.REQUESTED, db_index=True)
    fee = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    notes = models.TextField(blank=True)
    status_reason = models.TextField(blank=True, help_text="Reason for rejection / return / cancellation / reschedule.")
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                     related_name="+")
    confirmed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                     related_name="+")
    confirmed_at = models.DateTimeField(null=True, blank=True)
    reminder_sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["start_at"]
        indexes = [
            models.Index(fields=["tenant", "status", "start_at"]),
            models.Index(fields=["tenant", "notary", "start_at"], name="appt_tenant_notary_start"),  # calendar per notary
        ]
        constraints = [
            models.CheckConstraint(condition=Q(end_at__gt=models.F("start_at")), name="appointment_end_after_start"),
            # A1: no double-booking — confirmed/rescheduled appointments of one notary may not overlap.
            ExclusionConstraint(
                name="appointment_no_notary_overlap",
                expressions=[
                    ("notary", RangeOperators.EQUAL),
                    (TsTzRange("start_at", "end_at"), RangeOperators.OVERLAPS),
                ],
                condition=Q(status__in=["confirmed", "rescheduled"], notary__isnull=False),
            ),
        ]

    def __str__(self):
        return f"Appointment #{self.pk} {self.client} {self.start_at:%Y-%m-%d %H:%M} [{self.status}]"

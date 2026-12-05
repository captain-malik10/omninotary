from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone

from core.models import TenantOwnedModel


class NotarialAct(TenantOwnedModel):
    class ActType(models.TextChoices):
        AFFIDAVIT = "affidavit", "Affidavit / oath"
        ACKNOWLEDGMENT = "acknowledgment", "Acknowledgment"
        CERTIFIED_COPY = "certified_copy", "Certified copy"
        WITNESSING = "witnessing", "Signature witnessing"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        IN_PROGRESS = "in_progress", "In progress"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    appointment = models.ForeignKey("scheduling.Appointment", on_delete=models.PROTECT, null=True, blank=True,
                                    related_name="notarial_acts")
    client = models.ForeignKey("clients.Client", on_delete=models.PROTECT, related_name="notarial_acts")
    service = models.ForeignKey("scheduling.Service", on_delete=models.PROTECT, null=True, blank=True,
                                related_name="notarial_acts")
    notary = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="notarial_acts")
    act_type = models.CharField(max_length=30, choices=ActType.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT, db_index=True)
    location = models.CharField(max_length=255, blank=True)
    mode = models.CharField(max_length=20, choices=[("in_person", "In person"), ("remote_demo", "Remote (demo)")],
                            default="in_person")
    parties = models.JSONField(default=list, blank=True,
                               help_text='[{"name": "...", "role": "signer|witness|...", "id_check": <id>}]')
    evidence = models.ManyToManyField("documents.Document", blank=True, related_name="notarial_acts")
    identity_check = models.ForeignKey("clients.IdentityCheck", on_delete=models.PROTECT, null=True, blank=True,
                                       related_name="notarial_acts")
    outcome = models.TextField(blank=True)
    performed_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["tenant", "status"])]

    def __str__(self):
        return f"NotarialAct #{self.pk} {self.get_act_type_display()} [{self.status}]"


class JournalSequence(models.Model):
    """Per-tenant, per-year counter for gap-free sequential journal references (row-locked on use)."""

    tenant = models.ForeignKey("accounts.Tenant", on_delete=models.PROTECT, related_name="journal_sequences")
    year = models.PositiveIntegerField()
    last_number = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["tenant", "year"], name="uniq_journal_sequence_tenant_year")]

    def __str__(self):
        return f"{self.tenant} {self.year}: {self.last_number}"

    @classmethod
    def next_number(cls, tenant, year=None):
        """Must be called inside transaction.atomic(); locks the row (select_for_update)."""
        year = year or timezone.now().year
        cls.objects.get_or_create(tenant=tenant, year=year)
        seq = cls.objects.select_for_update().get(tenant=tenant, year=year)
        seq.last_number += 1
        seq.save(update_fields=["last_number", "updated_at"])
        return year, seq.last_number


class ImmutableRecordError(Exception):
    pass


class NotaryJournalEntryQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ImmutableRecordError("Notary journal entries are append-only and cannot be updated.")

    def delete(self):
        raise ImmutableRecordError("Notary journal entries cannot be deleted.")


class NotaryJournalEntry(TenantOwnedModel):
    """Append-only journal. Guarded in Python (save/delete/queryset) AND by a PostgreSQL trigger (migration 0002).
    Corrections are new rows with entry_type=correction and supersedes -> original."""

    class EntryType(models.TextChoices):
        ORIGINAL = "original", "Original"
        CORRECTION = "correction", "Correction"

    act = models.ForeignKey(NotarialAct, on_delete=models.PROTECT, related_name="journal_entries")
    reference = models.CharField(max_length=32, help_text="e.g. NJ-2026-000001")
    sequence_number = models.PositiveIntegerField()
    entry_type = models.CharField(max_length=20, choices=EntryType.choices, default=EntryType.ORIGINAL)
    supersedes = models.ForeignKey("self", on_delete=models.PROTECT, null=True, blank=True,
                                   related_name="corrections")
    snapshot = models.JSONField(default=dict, help_text="Frozen copy of act data at the time of recording.")
    correction_reason = models.TextField(blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    recorded_at = models.DateTimeField(default=timezone.now)

    objects = NotaryJournalEntryQuerySet.as_manager()

    class Meta:
        ordering = ["sequence_number"]
        verbose_name_plural = "notary journal entries"
        indexes = [models.Index(fields=["tenant", "sequence_number"], name="journal_tenant_seq")]
        constraints = [
            models.UniqueConstraint(fields=["tenant", "reference"], name="uniq_journal_reference_per_tenant"),
            models.CheckConstraint(
                condition=(models.Q(entry_type="original", supersedes__isnull=True)
                           | models.Q(entry_type="correction", supersedes__isnull=False)),
                name="journal_correction_requires_supersedes",
            ),
        ]

    def __str__(self):
        return self.reference

    def save(self, *args, **kwargs):
        if self.pk is not None or not self._state.adding:
            raise ImmutableRecordError("Notary journal entries are append-only; create a correction entry instead.")
        if self.entry_type == self.EntryType.CORRECTION and not self.supersedes_id:
            raise ValidationError("A correction entry must reference the entry it supersedes.")
        if not self.reference:
            with transaction.atomic():
                year, number = JournalSequence.next_number(self.tenant, (self.recorded_at or timezone.now()).year)
                self.sequence_number = number
                self.reference = f"NJ-{year}-{number:06d}"
                return super().save(*args, **kwargs)
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ImmutableRecordError("Notary journal entries cannot be deleted.")


class SignatureRecord(TenantOwnedModel):
    class SignatureType(models.TextChoices):
        DEMO_ESIGNATURE = "demo_esignature", "Demo e-signature (no legal validity)"
        WET_INK = "wet_ink", "Wet-ink signature (recorded)"
        SEAL = "seal", "Notary seal / stamp (recorded)"

    act = models.ForeignKey(NotarialAct, on_delete=models.PROTECT, null=True, blank=True,
                            related_name="signature_records")
    document = models.ForeignKey("documents.Document", on_delete=models.PROTECT, null=True, blank=True,
                                 related_name="signature_records")
    document_version = models.ForeignKey("documents.DocumentVersion", on_delete=models.PROTECT, null=True,
                                         blank=True, related_name="signature_records")
    signer_name = models.CharField(max_length=200)
    signer_role = models.CharField(max_length=50, help_text="signer, witness, notary, ...")
    signer_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="+")
    signature_type = models.CharField(max_length=20, choices=SignatureType.choices,
                                      default=SignatureType.DEMO_ESIGNATURE)
    seal_identifier = models.CharField(max_length=100, blank=True)
    is_demo = models.BooleanField(default=True)
    legally_compliant = models.BooleanField(
        default=False, help_text="Never True by default. Requires jurisdiction configuration + compliant provider."
    )
    provider_reference = models.CharField(max_length=64, blank=True)
    signed_at = models.DateTimeField(default=timezone.now)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-signed_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(act__isnull=False) | models.Q(document__isnull=False),
                name="signature_requires_act_or_document",
            ),
            models.CheckConstraint(
                condition=~models.Q(signature_type="demo_esignature", legally_compliant=True),
                name="demo_esignature_never_legally_compliant",
            ),
        ]

    def __str__(self):
        return f"{self.get_signature_type_display()} — {self.signer_name}"

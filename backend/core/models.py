from django.conf import settings
from django.db import models, transaction
from django.utils import timezone


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class TenantOwnedModel(TimeStampedModel):
    """Base for every business model: shared-schema multi-tenancy via a tenant FK."""

    tenant = models.ForeignKey(
        "accounts.Tenant",
        on_delete=models.PROTECT,
        related_name="+",
        db_index=True,
    )

    class Meta:
        abstract = True


class ReferenceSequence(models.Model):
    """Per-tenant, per-prefix, per-year counter for human references (MAT-2026-0001, INV-2026-0001, RCT-…).
    Row-locked with select_for_update so concurrent requests never get duplicates."""

    tenant = models.ForeignKey("accounts.Tenant", on_delete=models.PROTECT, related_name="+")
    prefix = models.CharField(max_length=10)
    year = models.PositiveIntegerField()
    last_number = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant", "prefix", "year"], name="uniq_reference_sequence"),
        ]

    def __str__(self):
        return f"{self.prefix}-{self.year}: {self.last_number}"

    @classmethod
    def next_reference(cls, tenant, prefix, width=4, year=None):
        year = year or timezone.localdate().year
        with transaction.atomic():
            cls.objects.get_or_create(tenant=tenant, prefix=prefix, year=year)
            seq = cls.objects.select_for_update().get(tenant=tenant, prefix=prefix, year=year)
            seq.last_number += 1
            seq.save(update_fields=["last_number", "updated_at"])
        return f"{prefix}-{year}-{seq.last_number:0{width}d}"


def user_fk(related_name="+", null=True, **kwargs):
    """Helper for nullable user FKs (reviewer, assignee, ...)."""
    return models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL if null else models.PROTECT,
        null=null,
        blank=null,
        related_name=related_name,
        **kwargs,
    )

from django.conf import settings
from django.db import models

from core.models import TenantOwnedModel


class Client(TenantOwnedModel):
    class ClientType(models.TextChoices):
        INDIVIDUAL = "individual", "Individual"
        BUSINESS = "business", "Business"

    class IdentificationStatus(models.TextChoices):
        UNVERIFIED = "unverified", "Unverified"
        PENDING = "pending", "Pending review"
        VERIFIED = "verified", "Verified"
        REJECTED = "rejected", "Rejected"
        EXPIRED = "expired", "Expired"

    client_type = models.CharField(max_length=20, choices=ClientType.choices, default=ClientType.INDIVIDUAL)
    full_name = models.CharField(max_length=200, help_text="Individual name, or contact person for a business.")
    company_name = models.CharField(max_length=200, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=32, blank=True)
    address = models.TextField(blank=True)
    portal_user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="client_profile"
    )
    identification_status = models.CharField(
        max_length=20, choices=IdentificationStatus.choices, default=IdentificationStatus.UNVERIFIED, db_index=True
    )
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")

    class Meta:
        ordering = ["full_name"]
        indexes = [models.Index(fields=["tenant", "full_name"]), models.Index(fields=["tenant", "email"])]

    def __str__(self):
        return self.company_name or self.full_name

    @property
    def display_name(self):
        return f"{self.company_name} ({self.full_name})" if self.company_name else self.full_name


class ClientConsent(TenantOwnedModel):
    class ConsentType(models.TextChoices):
        DATA_PROCESSING = "data_processing", "Data processing"
        ELECTRONIC_COMMUNICATION = "electronic_communication", "Electronic communication"
        SMS_NOTIFICATIONS = "sms_notifications", "SMS notifications"
        DEMO_ESIGNATURE = "demo_esignature", "Demo e-signature"
        TERMS_OF_SERVICE = "terms_of_service", "Terms of service"

    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="consents")
    consent_type = models.CharField(max_length=40, choices=ConsentType.choices)
    granted = models.BooleanField(default=False)
    granted_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    text_version = models.CharField(max_length=32, default="v1")

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.client} — {self.consent_type} ({'granted' if self.granted else 'not granted'})"


class IdentityCheck(TenantOwnedModel):
    class IdType(models.TextChoices):
        NATIONAL_ID = "national_id", "National ID"
        PASSPORT = "passport", "Passport"
        DRIVERS_LICENSE = "drivers_license", "Driver's license"
        RESIDENCE_PERMIT = "residence_permit", "Residence permit"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        VERIFIED = "verified", "Verified"
        REJECTED = "rejected", "Rejected"
        EXPIRED = "expired", "Expired"

    class Method(models.TextChoices):
        MANUAL = "manual", "Manual review"
        DEMO_SIMULATED = "demo_simulated", "Simulated (demo adapter)"

    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="identity_checks")
    id_type = models.CharField(max_length=30, choices=IdType.choices)
    id_number_masked = models.CharField(
        max_length=64, help_text="Masked only, e.g. ****0001. Never store full real national IDs (PDF §8)."
    )
    evidence_document = models.ForeignKey(
        "documents.Document", on_delete=models.SET_NULL, null=True, blank=True, related_name="identity_checks"
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    method = models.CharField(max_length=20, choices=Method.choices, default=Method.MANUAL)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="identity_reviews")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    is_demo = models.BooleanField(default=False, help_text="True when produced by the demo identity adapter.")
    provider_reference = models.CharField(max_length=64, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["tenant", "status"])]

    def __str__(self):
        return f"IdentityCheck #{self.pk} {self.client} [{self.status}]"

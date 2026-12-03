import uuid

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.contrib.postgres.indexes import GinIndex
from django.db import models

from core.models import TenantOwnedModel


def document_upload_path(instance, filename):
    """Private, non-guessable storage path: tenant/<id>/documents/<doc id>/v<n>-<uuid>.<ext>"""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "bin"
    return (f"tenants/{instance.document.tenant_id}/documents/{instance.document_id}/"
            f"v{instance.version_number}-{uuid.uuid4().hex}.{ext}")


class Document(TenantOwnedModel):
    class Category(models.TextChoices):
        IDENTITY = "identity", "Identity evidence"
        ORIGINAL_DOCUMENT = "original_document", "Original document"
        SUPPORTING = "supporting", "Supporting evidence"
        DRAFT = "draft", "Draft"
        FINAL = "final", "Final / notarized output"
        CORRESPONDENCE = "correspondence", "Correspondence"
        CONTRACT = "contract", "Contract"
        COURT_FILING = "court_filing", "Court filing"
        INVOICE = "invoice", "Invoice / receipt"
        OTHER = "other", "Other"

    class Visibility(models.TextChoices):
        STAFF_ONLY = "staff_only", "Staff only"
        CLIENT_VISIBLE = "client_visible", "Visible to client"

    client = models.ForeignKey("clients.Client", on_delete=models.PROTECT, null=True, blank=True,
                               related_name="documents")
    matter = models.ForeignKey("matters.LegalMatter", on_delete=models.PROTECT, null=True, blank=True,
                               related_name="documents")
    act = models.ForeignKey("notary.NotarialAct", on_delete=models.PROTECT, null=True, blank=True,
                            related_name="documents")
    appointment = models.ForeignKey("scheduling.Appointment", on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="documents")
    title = models.CharField(max_length=255)
    category = models.CharField(max_length=30, choices=Category.choices, default=Category.OTHER, db_index=True)
    tags = ArrayField(models.CharField(max_length=50), default=list, blank=True)
    folder = models.CharField(max_length=200, blank=True, help_text="Logical folder path for the lawyer workbench.")
    visibility = models.CharField(max_length=20, choices=Visibility.choices, default=Visibility.STAFF_ONLY)
    is_sensitive = models.BooleanField(default=False)
    current_version_number = models.PositiveIntegerField(default=0)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="+")

    class Meta:
        ordering = ["-updated_at"]
        indexes = [
            models.Index(fields=["tenant", "category"]),
            GinIndex(fields=["tags"], name="document_tags_gin"),
        ]

    def __str__(self):
        return self.title


class DocumentVersion(TenantOwnedModel):
    """Immutable file version. Corrections = new version (PDF §3)."""

    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="versions")
    version_number = models.PositiveIntegerField()
    file = models.FileField(upload_to=document_upload_path, max_length=500)
    original_filename = models.CharField(max_length=255, blank=True)
    size_bytes = models.PositiveBigIntegerField(default=0)
    mime_type = models.CharField(max_length=100)
    sha256 = models.CharField(max_length=64, db_index=True)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="+")
    change_note = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-version_number"]
        constraints = [
            models.UniqueConstraint(fields=["document", "version_number"], name="uniq_document_version_number"),
        ]

    def __str__(self):
        return f"{self.document} v{self.version_number}"


class Template(TenantOwnedModel):
    class Category(models.TextChoices):
        AFFIDAVIT = "affidavit", "Affidavit"
        ACKNOWLEDGMENT = "acknowledgment", "Acknowledgment"
        POWER_OF_ATTORNEY = "power_of_attorney", "Power of attorney"
        CONTRACT = "contract", "Contract"
        LETTER = "letter", "Letter"
        CERTIFICATE = "certificate", "Certificate"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        IN_REVIEW = "in_review", "In review"
        APPROVED = "approved", "Approved"

    name = models.CharField(max_length=200)
    category = models.CharField(max_length=30, choices=Category.choices, default=Category.OTHER)
    body = models.TextField(help_text="Text with {{field}} placeholders.")
    fields = models.JSONField(
        default=list, blank=True,
        help_text='[{"name": "client_name", "label": "Client name", "type": "text", "required": true}]',
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT, db_index=True)
    version = models.PositiveIntegerField(default=1)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class DocumentRequest(TenantOwnedModel):
    """Staff asks a client to upload a document ("requested uploads")."""

    class Status(models.TextChoices):
        REQUESTED = "requested", "Requested"
        FULFILLED = "fulfilled", "Fulfilled"
        CANCELLED = "cancelled", "Cancelled"

    client = models.ForeignKey("clients.Client", on_delete=models.CASCADE, related_name="document_requests")
    matter = models.ForeignKey("matters.LegalMatter", on_delete=models.CASCADE, null=True, blank=True,
                               related_name="document_requests")
    appointment = models.ForeignKey("scheduling.Appointment", on_delete=models.CASCADE, null=True, blank=True,
                                    related_name="document_requests")
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    category = models.CharField(max_length=30, choices=Document.Category.choices, default=Document.Category.OTHER)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.REQUESTED, db_index=True)
    due_date = models.DateField(null=True, blank=True)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                     related_name="+")
    fulfilled_document = models.ForeignKey(Document, on_delete=models.SET_NULL, null=True, blank=True,
                                           related_name="fulfilled_requests")
    fulfilled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title} [{self.status}]"

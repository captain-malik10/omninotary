from django.conf import settings
from django.db import models

from core.models import TenantOwnedModel


class Message(TenantOwnedModel):
    """Secure message thread scoped to a client (optionally a matter or appointment).
    is_internal=True → staff-only note, never shown to the client."""

    client = models.ForeignKey("clients.Client", on_delete=models.CASCADE, related_name="messages")
    matter = models.ForeignKey("matters.LegalMatter", on_delete=models.CASCADE, null=True, blank=True,
                               related_name="messages")
    appointment = models.ForeignKey("scheduling.Appointment", on_delete=models.CASCADE, null=True, blank=True,
                                    related_name="messages")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="sent_messages")
    body = models.TextField()
    is_internal = models.BooleanField(default=False)
    attachment = models.ForeignKey("documents.Document", on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["tenant", "client", "created_at"])]

    def __str__(self):
        return f"Message #{self.pk} from {self.sender}"


class Notification(TenantOwnedModel):
    class Type(models.TextChoices):
        APPOINTMENT = "appointment", "Appointment"
        REMINDER = "reminder", "Reminder"
        IDENTITY = "identity", "Identity check"
        DOCUMENT = "document", "Document"
        DOCUMENT_REQUEST = "document_request", "Document request"
        MATTER = "matter", "Matter"
        TASK = "task", "Task"
        DEADLINE = "deadline", "Deadline"
        APPROVAL = "approval", "Approval"
        INVOICE = "invoice", "Invoice / payment"
        MESSAGE = "message", "Message"
        SYSTEM = "system", "System"

    class Channel(models.TextChoices):
        IN_APP = "in_app", "In-app"
        SMS_DEMO = "sms_demo", "SMS (demo)"
        EMAIL_DEMO = "email_demo", "Email (demo/console)"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    type = models.CharField(max_length=30, choices=Type.choices, default=Type.SYSTEM)
    title = models.CharField(max_length=255)
    body = models.TextField(blank=True)
    link = models.CharField(max_length=500, blank=True)
    channel = models.CharField(max_length=20, choices=Channel.choices, default=Channel.IN_APP)
    is_demo = models.BooleanField(default=False, help_text="True when sent via a demo adapter (SMS/email).")
    sent_at = models.DateTimeField(null=True, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "read_at"])]

    def __str__(self):
        return f"{self.title} → {self.user}"

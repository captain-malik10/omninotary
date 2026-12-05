from django.conf import settings
from django.db import models

from core.models import TenantOwnedModel


class LegalMatter(TenantOwnedModel):
    class Category(models.TextChoices):
        CORPORATE = "corporate", "Corporate / commercial"
        LITIGATION = "litigation", "Litigation"
        PROPERTY = "property", "Property / conveyancing"
        FAMILY = "family", "Family"
        EMPLOYMENT = "employment", "Employment"
        PROBATE = "probate", "Probate / succession"
        IMMIGRATION = "immigration", "Immigration"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        INTAKE = "intake", "Intake"
        CONFLICT_CHECK = "conflict_check", "Conflict check"
        OPEN = "open", "Open"
        IN_REVIEW = "in_review", "In review"
        CLOSED = "closed", "Closed"
        ARCHIVED = "archived", "Archived"

    matter_number = models.CharField(max_length=32, help_text="e.g. MAT-2026-0001")
    title = models.CharField(max_length=255)
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.OTHER)
    client = models.ForeignKey("clients.Client", on_delete=models.PROTECT, related_name="matters")
    responsible_lawyer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True,
                                           blank=True, related_name="responsible_matters")
    team = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="team_matters")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.INTAKE, db_index=True)
    description = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    is_sensitive = models.BooleanField(default=False, help_text="Restrict files to responsible lawyer/team/admin.")
    opened_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    archived_at = models.DateTimeField(null=True, blank=True)
    closure_notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["tenant", "matter_number"], name="uniq_matter_number_per_tenant"),
        ]
        indexes = [models.Index(fields=["tenant", "status"])]

    def __str__(self):
        return f"{self.matter_number} {self.title}"


class MatterParty(TenantOwnedModel):
    class PartyRole(models.TextChoices):
        CLIENT = "client", "Client"
        OPPOSING_PARTY = "opposing_party", "Opposing party"
        OPPOSING_COUNSEL = "opposing_counsel", "Opposing counsel"
        WITNESS = "witness", "Witness"
        RELATED_PARTY = "related_party", "Related party"
        OTHER = "other", "Other"

    matter = models.ForeignKey(LegalMatter, on_delete=models.CASCADE, related_name="parties")
    name = models.CharField(max_length=200, db_index=True)
    role = models.CharField(max_length=30, choices=PartyRole.choices, default=PartyRole.OTHER)
    organization = models.CharField(max_length=200, blank=True, db_index=True)
    contact = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "matter parties"

    def __str__(self):
        return f"{self.name} ({self.role})"


class ConflictCheck(TenantOwnedModel):
    class Status(models.TextChoices):
        CLEAR = "clear", "Clear"
        POTENTIAL_CONFLICT = "potential_conflict", "Potential conflict"
        RESOLVED = "resolved", "Resolved"

    matter = models.ForeignKey(LegalMatter, on_delete=models.CASCADE, null=True, blank=True,
                               related_name="conflict_checks")
    search_terms = models.JSONField(default=list, help_text="Names / organisations searched.")
    results = models.JSONField(default=list, blank=True, help_text="Matches found (clients, parties, matters).")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.CLEAR)
    resolution_notes = models.TextField(blank=True)
    checked_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")
    resolved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="+")
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"ConflictCheck #{self.pk} [{self.status}]"


class MatterTask(TenantOwnedModel):
    class Priority(models.TextChoices):
        LOW = "low", "Low"
        MEDIUM = "medium", "Medium"
        HIGH = "high", "High"
        URGENT = "urgent", "Urgent"

    class Status(models.TextChoices):
        TODO = "todo", "To do"
        IN_PROGRESS = "in_progress", "In progress"
        IN_REVIEW = "in_review", "In review"
        DONE = "done", "Done"

    matter = models.ForeignKey(LegalMatter, on_delete=models.CASCADE, related_name="tasks")
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    assignee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="assigned_tasks")
    priority = models.CharField(max_length=10, choices=Priority.choices, default=Priority.MEDIUM)
    priority_rank = models.PositiveSmallIntegerField(
        default=2, editable=False, db_index=True, help_text="urgent=4 > high=3 > medium=2 > low=1 (derived)."
    )
    due_date = models.DateField(null=True, blank=True, db_index=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.TODO, db_index=True)
    is_restricted = models.BooleanField(default=False, help_text="Assistants may not update restricted tasks.")
    requires_review = models.BooleanField(default=False)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="review_tasks")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")

    PRIORITY_RANK = {"low": 1, "medium": 2, "high": 3, "urgent": 4}

    class Meta:
        ordering = ["-priority_rank", models.F("due_date").asc(nulls_last=True), "id"]
        indexes = [models.Index(fields=["tenant", "status", "due_date"])]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        self.priority_rank = self.PRIORITY_RANK.get(self.priority, 2)
        if "update_fields" in kwargs and kwargs["update_fields"] is not None and "priority" in kwargs["update_fields"]:
            kwargs["update_fields"] = set(kwargs["update_fields"]) | {"priority_rank"}
        super().save(*args, **kwargs)


class TaskComment(TenantOwnedModel):
    task = models.ForeignKey(MatterTask, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    body = models.TextField()

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"Comment by {self.author} on {self.task}"


class Deadline(TenantOwnedModel):
    class Kind(models.TextChoices):
        FILING = "filing", "Filing"
        HEARING = "hearing", "Hearing"
        MILESTONE = "milestone", "Milestone"
        LIMITATION = "limitation", "Limitation period"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        MET = "met", "Met"
        MISSED = "missed", "Missed"
        CANCELLED = "cancelled", "Cancelled"

    matter = models.ForeignKey(LegalMatter, on_delete=models.CASCADE, related_name="deadlines")
    title = models.CharField(max_length=255)
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.OTHER)
    due_at = models.DateTimeField(db_index=True)
    remind_days_before = models.PositiveSmallIntegerField(default=3)
    reminder_sent_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="deadlines")

    class Meta:
        ordering = ["due_at"]
        indexes = [models.Index(fields=["tenant", "status", "due_at"], name="deadline_tenant_status_due")]

    def __str__(self):
        return f"{self.title} ({self.due_at:%Y-%m-%d})"


class Approval(TenantOwnedModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    matter = models.ForeignKey(LegalMatter, on_delete=models.CASCADE, null=True, blank=True, related_name="approvals")
    document = models.ForeignKey("documents.Document", on_delete=models.CASCADE, null=True, blank=True,
                                 related_name="approvals")
    template = models.ForeignKey("documents.Template", on_delete=models.CASCADE, null=True, blank=True,
                                 related_name="approvals")
    title = models.CharField(max_length=255, blank=True)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    approver = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
                                 related_name="approvals_to_decide")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    comment = models.TextField(blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(models.Q(matter__isnull=False) | models.Q(document__isnull=False)
                           | models.Q(template__isnull=False)),
                name="approval_requires_subject",
            ),
        ]

    def __str__(self):
        return f"Approval #{self.pk} [{self.status}]"

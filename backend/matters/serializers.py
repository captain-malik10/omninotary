from rest_framework import serializers

from core.serializers import TenantModelSerializer

from .models import Approval, ConflictCheck, Deadline, LegalMatter, MatterParty, MatterTask, TaskComment


class MatterPartySerializer(TenantModelSerializer):
    class Meta:
        model = MatterParty
        fields = ["id", "tenant", "matter", "name", "role", "organization", "contact", "created_at", "updated_at"]


class LegalMatterSerializer(TenantModelSerializer):
    client_name = serializers.CharField(source="client.display_name", read_only=True)
    responsible_lawyer_name = serializers.CharField(source="responsible_lawyer.full_name", read_only=True, default=None)
    parties = MatterPartySerializer(many=True, read_only=True)
    latest_conflict_check = serializers.SerializerMethodField()
    task_counts = serializers.SerializerMethodField()

    class Meta:
        model = LegalMatter
        fields = [
            "id",
            "tenant",
            "matter_number",
            "title",
            "category",
            "client",
            "client_name",
            "responsible_lawyer",
            "responsible_lawyer_name",
            "team",
            "status",
            "description",
            "notes",
            "is_sensitive",
            "opened_at",
            "closed_at",
            "archived_at",
            "closure_notes",
            "parties",
            "latest_conflict_check",
            "task_counts",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "matter_number",
            "status",
            "opened_at",
            "closed_at",
            "archived_at",
            "closure_notes",
            "responsible_lawyer",
        ]

    def get_latest_conflict_check(self, obj) -> dict:
        checks = sorted(obj.conflict_checks.all(), key=lambda x: (x.created_at, x.id), reverse=True)
        c = checks[0] if checks else None
        return {"id": c.id, "status": c.status, "hits": len(c.results or []), "created_at": c.created_at} if c else None

    def get_task_counts(self, obj) -> dict[str, int]:
        counts = {s: 0 for s, _ in MatterTask.Status.choices}
        for t in obj.tasks.all():
            counts[t.status] += 1
        return counts


class ClientMatterSerializer(serializers.ModelSerializer):
    """Limited matter view for the client portal (no internal notes, no team)."""

    responsible_lawyer_name = serializers.CharField(source="responsible_lawyer.full_name", read_only=True, default=None)
    deadlines = serializers.SerializerMethodField()

    class Meta:
        model = LegalMatter
        fields = [
            "id",
            "matter_number",
            "title",
            "category",
            "status",
            "description",
            "responsible_lawyer_name",
            "opened_at",
            "closed_at",
            "deadlines",
            "created_at",
        ]

    def get_deadlines(self, obj) -> list[dict]:
        rows = [d for d in obj.deadlines.all() if d.kind in ("hearing", "milestone")]
        return [
            {"title": d.title, "kind": d.kind, "due_at": d.due_at, "status": d.status}
            for d in sorted(rows, key=lambda d: d.due_at)
        ]


class ConflictCheckSerializer(TenantModelSerializer):
    extra_terms = serializers.ListField(
        child=serializers.CharField(max_length=200),
        write_only=True,
        required=False,
        help_text="Additional names/organisations to search.",
    )

    class Meta:
        model = ConflictCheck
        fields = [
            "id",
            "tenant",
            "matter",
            "search_terms",
            "extra_terms",
            "results",
            "status",
            "resolution_notes",
            "checked_by",
            "resolved_by",
            "resolved_at",
            "created_at",
        ]
        read_only_fields = [
            "search_terms",
            "results",
            "status",
            "resolution_notes",
            "checked_by",
            "resolved_by",
            "resolved_at",
        ]


class ResolveConflictSerializer(serializers.Serializer):
    resolution_notes = serializers.CharField()


class TaskCommentSerializer(TenantModelSerializer):
    author_name = serializers.CharField(source="author.full_name", read_only=True)

    class Meta:
        model = TaskComment
        fields = ["id", "tenant", "task", "author", "author_name", "body", "created_at"]
        read_only_fields = ["task", "author"]


class MatterTaskSerializer(TenantModelSerializer):
    assignee_name = serializers.CharField(source="assignee.full_name", read_only=True, default=None)
    is_overdue = serializers.SerializerMethodField()
    comments_count = serializers.SerializerMethodField()

    class Meta:
        model = MatterTask
        fields = [
            "id",
            "tenant",
            "matter",
            "title",
            "description",
            "assignee",
            "assignee_name",
            "priority",
            "priority_rank",
            "due_date",
            "status",
            "is_restricted",
            "requires_review",
            "reviewer",
            "reviewed_at",
            "completed_at",
            "is_overdue",
            "comments_count",
            "created_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["status", "priority_rank", "reviewed_at", "completed_at", "created_by"]
        extra_kwargs = {"matter": {"required": False}}

    def get_comments_count(self, obj) -> int:
        # Annotated by the views (n_comments) to avoid one COUNT query per task.
        n = getattr(obj, "n_comments", None)
        return n if n is not None else obj.comments.count()

    def get_is_overdue(self, obj) -> bool:
        from django.utils import timezone

        return bool(obj.due_date and obj.status != MatterTask.Status.DONE and obj.due_date < timezone.localdate())

    def validate(self, attrs):
        requires = attrs.get("requires_review", getattr(self.instance, "requires_review", False))
        reviewer = attrs.get("reviewer", getattr(self.instance, "reviewer", None))
        if requires and reviewer is None:
            raise serializers.ValidationError({"reviewer": "Tasks that require review need a reviewer."})
        for f in ("assignee", "reviewer"):
            u = attrs.get(f)
            if u is not None and u.role_id == "client":
                raise serializers.ValidationError({f: "Must be a staff member."})
        return attrs


class TaskTransitionSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=MatterTask.Status.choices)


class TaskReviewSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=["approve", "reject"])
    comment = serializers.CharField(required=False, allow_blank=True, default="")


class DeadlineSerializer(TenantModelSerializer):
    matter_number = serializers.CharField(source="matter.matter_number", read_only=True)

    class Meta:
        model = Deadline
        fields = [
            "id",
            "tenant",
            "matter",
            "matter_number",
            "title",
            "kind",
            "due_at",
            "remind_days_before",
            "reminder_sent_at",
            "status",
            "assigned_to",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["reminder_sent_at"]


class ApprovalSerializer(TenantModelSerializer):
    requested_by_name = serializers.CharField(source="requested_by.full_name", read_only=True)
    approver_name = serializers.CharField(source="approver.full_name", read_only=True, default=None)

    class Meta:
        model = Approval
        fields = [
            "id",
            "tenant",
            "matter",
            "document",
            "template",
            "title",
            "requested_by",
            "requested_by_name",
            "approver",
            "approver_name",
            "status",
            "comment",
            "decided_at",
            "created_at",
        ]
        read_only_fields = ["requested_by", "status", "comment", "decided_at"]

    def validate(self, attrs):
        if not any(attrs.get(k) for k in ("matter", "document", "template")):
            raise serializers.ValidationError("An approval needs a matter, document or template.")
        approver = attrs.get("approver")
        if approver is not None and approver.role_id not in ("lawyer", "firm_admin", "notary"):
            raise serializers.ValidationError({"approver": "Approver must be a lawyer, notary or firm admin."})
        return attrs


class ApprovalDecisionSerializer(serializers.Serializer):
    comment = serializers.CharField(required=False, allow_blank=True, default="")


class CloseMatterSerializer(serializers.Serializer):
    closure_notes = serializers.CharField(required=False, allow_blank=True, default="")


class AssignLawyerSerializer(serializers.Serializer):
    lawyer = serializers.IntegerField()

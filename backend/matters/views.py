from django.db.models import Count
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from accounts.models import User
from audit.services import log_event
from core import roles
from core.mixins import TenantScopedViewSetMixin
from core.permissions import HasAnyRole, IsStaff

from . import services
from .access import SensitiveMatterScopeMixin
from .models import Approval, ConflictCheck, Deadline, LegalMatter, MatterParty, MatterTask, TaskComment
from .serializers import (
    ApprovalDecisionSerializer,
    ApprovalSerializer,
    AssignLawyerSerializer,
    CloseMatterSerializer,
    ConflictCheckSerializer,
    DeadlineSerializer,
    LegalMatterSerializer,
    MatterPartySerializer,
    MatterTaskSerializer,
    ResolveConflictSerializer,
    TaskCommentSerializer,
    TaskReviewSerializer,
    TaskTransitionSerializer,
)

INTAKE_ROLES = (*roles.LEGAL_ROLES, roles.ASSISTANT)


@extend_schema_view(
    list=extend_schema(summary="List legal matters (PDF §6)"),
    create=extend_schema(summary="Open intake for a new matter (PDF §6)"),
)
class LegalMatterViewSet(SensitiveMatterScopeMixin, TenantScopedViewSetMixin, viewsets.ModelViewSet):
    """GET/POST /api/matters; workflow: conflict-check → assign-lawyer → open → (submit-review) → close → archive."""

    matter_field = None  # the queryset is LegalMatter itself (sensitive matters hidden from non-team staff, D77)

    queryset = LegalMatter.objects.select_related("client", "responsible_lawyer").prefetch_related(
        "parties", "tasks", "team", "conflict_checks"
    )
    serializer_class = LegalMatterSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]
    action_permissions = {
        "list": [IsStaff],
        "retrieve": [IsStaff],
        "tasks": [IsStaff],
        "conflict_check": [IsStaff],
        "create": [HasAnyRole(*INTAKE_ROLES)],
        "partial_update": [HasAnyRole(*INTAKE_ROLES)],
        "*": [HasAnyRole(*roles.LEGAL_ROLES)],
    }
    filterset_fields = {
        "status": ["exact", "in"],
        "category": ["exact"],
        "client": ["exact"],
        "responsible_lawyer": ["exact"],
        "is_sensitive": ["exact"],
    }
    search_fields = ["matter_number", "title", "client__full_name", "client__company_name"]
    ordering_fields = ["created_at", "matter_number", "status"]

    def perform_create(self, serializer):
        d = dict(serializer.validated_data)
        matter = services.create_matter(self.request, tenant=self.get_request_tenant(), **d)
        serializer.instance = matter

    def perform_update(self, serializer):
        if serializer.instance.status in (LegalMatter.Status.CLOSED, LegalMatter.Status.ARCHIVED):
            from core.exceptions import WorkflowError

            raise WorkflowError("matter_locked", f"Matter is {serializer.instance.status} and read-only.")
        super().perform_update(serializer)

    @extend_schema(request=ConflictCheckSerializer, responses={201: ConflictCheckSerializer})
    @action(detail=True, methods=["post"], url_path="conflict-check")
    def conflict_check(self, request, pk=None):
        matter = self.get_object()
        terms = request.data.get("extra_terms") or []
        if not isinstance(terms, list):
            raise ValidationError({"extra_terms": "Must be a list of strings."})
        check = services.run_conflict_check(request, tenant=matter.tenant, matter=matter, extra_terms=terms)
        return Response(ConflictCheckSerializer(check).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=AssignLawyerSerializer, responses={200: LegalMatterSerializer})
    @action(detail=True, methods=["post"], url_path="assign-lawyer")
    def assign_lawyer(self, request, pk=None):
        matter = self.get_object()
        s = AssignLawyerSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        lawyer = User.objects.filter(pk=s.validated_data["lawyer"], tenant=matter.tenant).first()
        if lawyer is None:
            raise ValidationError({"lawyer": "Unknown user."})
        return Response(self.get_serializer(services.assign_lawyer(request, matter, lawyer)).data)

    @extend_schema(request=None, responses={200: LegalMatterSerializer})
    @action(detail=True, methods=["post"])
    def open(self, request, pk=None):
        return Response(self.get_serializer(services.open_matter(request, self.get_object())).data)

    @extend_schema(request=None, responses={200: LegalMatterSerializer})
    @action(detail=True, methods=["post"], url_path="submit-review")
    def submit_review(self, request, pk=None):
        return Response(self.get_serializer(services.submit_matter_review(request, self.get_object())).data)

    @extend_schema(request=CloseMatterSerializer, responses={200: LegalMatterSerializer})
    @action(detail=True, methods=["post"])
    def close(self, request, pk=None):
        s = CloseMatterSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        matter = services.close_matter(request, self.get_object(), s.validated_data["closure_notes"])
        return Response(self.get_serializer(matter).data)

    @extend_schema(request=None, responses={200: LegalMatterSerializer})
    @action(detail=True, methods=["post"])
    def archive(self, request, pk=None):
        return Response(self.get_serializer(services.archive_matter(request, self.get_object())).data)

    @extend_schema(
        methods=["GET"], summary="List a matter's tasks (PDF §6)", responses={200: MatterTaskSerializer(many=True)}
    )
    @extend_schema(
        methods=["POST"],
        summary="Add a task to a matter (PDF §6)",
        request=MatterTaskSerializer,
        responses={201: MatterTaskSerializer},
    )
    @action(detail=True, methods=["get", "post"])
    def tasks(self, request, pk=None):
        """GET/POST /api/matters/{id}/tasks"""
        matter = self.get_object()
        if request.method == "GET":
            qs = (
                matter.tasks.select_related("assignee")
                .annotate(n_comments=Count("comments"))
                .order_by(*MatterTask._meta.ordering)
            )
            return Response(MatterTaskSerializer(qs, many=True, context=self.get_serializer_context()).data)
        if matter.status in (LegalMatter.Status.CLOSED, LegalMatter.Status.ARCHIVED):
            from core.exceptions import WorkflowError

            raise WorkflowError("matter_locked", f"Matter is {matter.status}; no new tasks.")
        s = MatterTaskSerializer(data=request.data, context=self.get_serializer_context())
        s.is_valid(raise_exception=True)
        task = s.save(tenant=matter.tenant, matter=matter, created_by=request.user)
        log_event(request, "task.created", task, metadata={"matter": matter.matter_number})
        if task.assignee_id:
            from comms.models import Notification
            from comms.services import notify

            notify(
                task.assignee,
                tenant=task.tenant,
                type=Notification.Type.TASK,
                title=f"New task: {task.title}",
                body=f"{matter.matter_number} — due {task.due_date or 'n/a'}",
                link=f"/matters/{matter.pk}",
            )
        return Response(
            MatterTaskSerializer(task, context=self.get_serializer_context()).data, status=status.HTTP_201_CREATED
        )


class MatterPartyViewSet(SensitiveMatterScopeMixin, TenantScopedViewSetMixin, viewsets.ModelViewSet):
    queryset = MatterParty.objects.select_related("matter")
    serializer_class = MatterPartySerializer
    action_permissions = {"list": [IsStaff], "retrieve": [IsStaff], "*": [HasAnyRole(*INTAKE_ROLES)]}
    filterset_fields = ["matter", "role"]
    search_fields = ["name", "organization"]
    audit_prefix = "matter_party"


class ConflictCheckViewSet(
    SensitiveMatterScopeMixin,
    TenantScopedViewSetMixin,
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Standalone search (no matter) or matter-linked; POST /api/conflict-checks/{id}/resolve records resolution."""

    queryset = ConflictCheck.objects.select_related("matter")
    serializer_class = ConflictCheckSerializer
    action_permissions = {"resolve": [HasAnyRole(*roles.LEGAL_ROLES)], "*": [IsStaff]}
    filterset_fields = ["matter", "status"]

    def create(self, request, *args, **kwargs):
        s = self.get_serializer(data=request.data)
        s.is_valid(raise_exception=True)
        check = services.run_conflict_check(
            request,
            tenant=self.get_request_tenant(),
            matter=s.validated_data.get("matter"),
            extra_terms=s.validated_data.get("extra_terms"),
        )
        return Response(self.get_serializer(check).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=ResolveConflictSerializer, responses={200: ConflictCheckSerializer})
    @action(detail=True, methods=["post"])
    def resolve(self, request, pk=None):
        s = ResolveConflictSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        check = services.resolve_conflict(request, self.get_object(), s.validated_data["resolution_notes"])
        return Response(self.get_serializer(check).data)


class MatterTaskViewSet(SensitiveMatterScopeMixin, TenantScopedViewSetMixin, viewsets.ModelViewSet):
    """Tasks across matters (filters: matter, assignee, status, overdue). Status changes via /transition and /review."""

    queryset = (
        MatterTask.objects.select_related("matter", "assignee", "reviewer")
        .annotate(n_comments=Count("comments"))
        .order_by(*MatterTask._meta.ordering)
    )  # GROUP BY drops Meta.ordering
    serializer_class = MatterTaskSerializer
    permission_classes = [IsStaff]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    filterset_fields = {
        "matter": ["exact"],
        "assignee": ["exact"],
        "status": ["exact", "in"],
        "priority": ["exact"],
        "due_date": ["lt", "lte", "gte"],
        "requires_review": ["exact"],
    }
    search_fields = ["title", "description"]
    ordering_fields = ["priority_rank", "due_date", "created_at"]
    audit_prefix = "task"

    def get_queryset(self):
        qs = super().get_queryset()
        if self.request.query_params.get("overdue") in ("1", "true"):
            from django.utils import timezone

            qs = qs.exclude(status=MatterTask.Status.DONE).filter(due_date__lt=timezone.localdate())
        return qs

    def perform_create(self, serializer):
        if not serializer.validated_data.get("matter"):
            raise ValidationError({"matter": "This field is required."})
        instance = serializer.save(tenant=self.get_request_tenant(), created_by=self.request.user)
        log_event(self.request, "task.created", instance)

    def perform_update(self, serializer):
        services.ensure_can_edit_task(self.request.user, serializer.instance)
        if self.request.user.role_id == roles.ASSISTANT and serializer.validated_data.get("is_restricted"):
            from rest_framework.exceptions import PermissionDenied

            raise PermissionDenied("Assistants cannot restrict tasks.")
        super().perform_update(serializer)

    def perform_destroy(self, instance):
        services.ensure_can_edit_task(self.request.user, instance)
        if self.request.user.role_id not in roles.LEGAL_ROLES:
            from rest_framework.exceptions import PermissionDenied

            raise PermissionDenied("Only lawyers or firm admins can delete tasks.")
        super().perform_destroy(instance)

    @extend_schema(request=TaskTransitionSerializer, responses={200: MatterTaskSerializer})
    @action(detail=True, methods=["post"])
    def transition(self, request, pk=None):
        s = TaskTransitionSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        task = services.transition_task(request, self.get_object(), s.validated_data["status"])
        return Response(self.get_serializer(task).data)

    @extend_schema(request=TaskReviewSerializer, responses={200: MatterTaskSerializer})
    @action(detail=True, methods=["post"])
    def review(self, request, pk=None):
        s = TaskReviewSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        task = services.review_task(
            request, self.get_object(), s.validated_data["decision"], s.validated_data["comment"]
        )
        return Response(self.get_serializer(task).data)

    @extend_schema(methods=["GET"], responses={200: TaskCommentSerializer(many=True)})
    @extend_schema(methods=["POST"], request=TaskCommentSerializer, responses={201: TaskCommentSerializer})
    @action(detail=True, methods=["get", "post"])
    def comments(self, request, pk=None):
        task = self.get_object()
        if request.method == "GET":
            return Response(TaskCommentSerializer(task.comments.select_related("author"), many=True).data)
        s = TaskCommentSerializer(data=request.data, context=self.get_serializer_context())
        s.is_valid(raise_exception=True)
        comment = s.save(tenant=task.tenant, task=task, author=request.user)
        log_event(request, "task.commented", task, metadata={"comment": comment.pk})
        return Response(TaskCommentSerializer(comment).data, status=status.HTTP_201_CREATED)


class TaskCommentViewSet(
    SensitiveMatterScopeMixin,
    TenantScopedViewSetMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    matter_field = "task__matter"
    queryset = TaskComment.objects.select_related("author", "task")
    serializer_class = TaskCommentSerializer
    permission_classes = [IsStaff]
    filterset_fields = ["task", "author"]


class DeadlineViewSet(SensitiveMatterScopeMixin, TenantScopedViewSetMixin, viewsets.ModelViewSet):
    queryset = Deadline.objects.select_related("matter", "assigned_to")
    serializer_class = DeadlineSerializer
    action_permissions = {"list": [IsStaff], "retrieve": [IsStaff], "*": [HasAnyRole(*INTAKE_ROLES)]}
    filterset_fields = {
        "matter": ["exact"],
        "status": ["exact"],
        "kind": ["exact"],
        "assigned_to": ["exact"],
        "due_at": ["gte", "lte"],
    }
    ordering_fields = ["due_at"]


class ApprovalViewSet(
    SensitiveMatterScopeMixin,
    TenantScopedViewSetMixin,
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Request (POST), approve (POST {id}/approve), reject (POST {id}/reject with comment)."""

    queryset = Approval.objects.select_related("requested_by", "approver", "matter", "document", "template")
    serializer_class = ApprovalSerializer
    action_permissions = {
        "approve": [HasAnyRole(roles.LAWYER, roles.FIRM_ADMIN, roles.NOTARY)],
        "reject": [HasAnyRole(roles.LAWYER, roles.FIRM_ADMIN, roles.NOTARY)],
        "*": [IsStaff],
    }
    filterset_fields = ["matter", "document", "template", "status", "approver", "requested_by"]

    def perform_create(self, serializer):
        instance = serializer.save(tenant=self.get_request_tenant(), requested_by=self.request.user)
        log_event(self.request, "approval.requested", instance)
        if instance.approver_id:
            from comms.models import Notification
            from comms.services import notify

            notify(
                instance.approver,
                tenant=instance.tenant,
                type=Notification.Type.APPROVAL,
                title=f"Approval requested: {instance.title or instance.pk}",
            )

    def _decide(self, request, decision):
        s = ApprovalDecisionSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        approval = services.decide_approval(request, self.get_object(), decision, s.validated_data["comment"])
        return Response(self.get_serializer(approval).data)

    @extend_schema(request=ApprovalDecisionSerializer, responses={200: ApprovalSerializer})
    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return self._decide(request, "approve")

    @extend_schema(request=ApprovalDecisionSerializer, responses={200: ApprovalSerializer})
    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        return self._decide(request, "reject")

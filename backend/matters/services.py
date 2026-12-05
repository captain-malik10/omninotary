from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from audit.services import log_event
from comms.models import Notification
from comms.services import notify, notify_client
from core import roles
from core.exceptions import WorkflowError
from core.models import ReferenceSequence

from .models import Approval, ConflictCheck, LegalMatter, MatterTask

M = LegalMatter.Status


# ------------------------------------------------------------------ matters
@transaction.atomic
def create_matter(request, *, tenant, **fields):
    fields.pop("tenant", None)
    team = fields.pop("team", None)
    matter = LegalMatter.objects.create(
        tenant=tenant, matter_number=ReferenceSequence.next_reference(tenant, "MAT"), status=M.INTAKE, **fields
    )
    if team:
        matter.team.set(team)
    creator = getattr(request, "user", None)
    if creator is not None and getattr(creator, "role_id", None) in roles.STAFF_ROLES:
        matter.team.add(creator)  # the intake creator keeps access to a sensitive matter (D77)
    log_event(request, "matter.created", matter, metadata={"matter_number": matter.matter_number})
    return matter


def _terms_for(matter, extra_terms):
    terms = set()
    if matter is not None:
        terms |= {matter.client.full_name, matter.client.company_name}
        for p in matter.parties.all():
            terms |= {p.name, p.organization}
    terms |= set(extra_terms or [])
    return sorted({t.strip() for t in terms if t and len(t.strip()) >= 3}, key=str.lower)


def search_conflicts(tenant, terms, matter=None):
    """Find clients / matter parties of the same firm whose names or organisations match any term."""
    from clients.models import Client
    from matters.models import MatterParty

    results = []
    for term in terms:
        cq = Client.objects.filter(tenant=tenant).filter(Q(full_name__icontains=term) | Q(company_name__icontains=term))
        if matter is not None:
            cq = cq.exclude(pk=matter.client_id)
        for c in cq[:50]:
            results.append(
                {
                    "type": "client",
                    "id": c.pk,
                    "name": c.display_name,
                    "matched_term": term,
                    "matters": list(c.matters.values_list("matter_number", flat=True)[:10]),
                }
            )
        pq = MatterParty.objects.filter(tenant=tenant).filter(Q(name__icontains=term) | Q(organization__icontains=term))
        if matter is not None:
            pq = pq.exclude(matter=matter)
        for p in pq.select_related("matter")[:50]:
            results.append(
                {
                    "type": "matter_party",
                    "id": p.pk,
                    "name": p.name,
                    "organization": p.organization,
                    "role": p.role,
                    "matter_number": p.matter.matter_number,
                    "matched_term": term,
                }
            )
    # de-duplicate (same object matched by several terms)
    seen, unique = set(), []
    for r in results:
        key = (r["type"], r["id"])
        if key not in seen:
            seen.add(key)
            unique.append(r)
    return unique


@transaction.atomic
def run_conflict_check(request, *, tenant, matter=None, extra_terms=None):
    terms = _terms_for(matter, extra_terms)
    if not terms:
        raise ValidationError({"search_terms": "Provide at least one name or organisation (3+ characters)."})
    results = search_conflicts(tenant, terms, matter)
    check = ConflictCheck.objects.create(
        tenant=tenant,
        matter=matter,
        search_terms=terms,
        results=results,
        checked_by=request.user,
        status=ConflictCheck.Status.POTENTIAL_CONFLICT if results else ConflictCheck.Status.CLEAR,
    )
    if matter is not None and matter.status == M.INTAKE:
        matter.status = M.CONFLICT_CHECK
        matter.save(update_fields=["status", "updated_at"])
    log_event(
        request,
        "conflict_check.run",
        check,
        metadata={"status": check.status, "hits": len(results), "matter": getattr(matter, "pk", None)},
    )
    return check


@transaction.atomic
def resolve_conflict(request, check, notes):
    if not str(notes or "").strip():
        raise ValidationError({"resolution_notes": "Resolution notes are required."})
    if check.status != ConflictCheck.Status.POTENTIAL_CONFLICT:
        raise WorkflowError("invalid_transition", f"Conflict check is {check.status}; nothing to resolve.")
    check.status = ConflictCheck.Status.RESOLVED
    check.resolution_notes = notes
    check.resolved_by = request.user
    check.resolved_at = timezone.now()
    check.save()
    log_event(request, "conflict_check.resolved", check)
    return check


def assign_lawyer(request, matter, lawyer):
    if lawyer.tenant_id != matter.tenant_id or lawyer.role_id not in roles.LEGAL_ROLES or not lawyer.is_active:
        raise ValidationError({"lawyer": "Must be an active lawyer (or firm admin) of this firm."})
    if matter.status in (M.CLOSED, M.ARCHIVED):
        raise WorkflowError("invalid_transition", f"Matter is {matter.status}.")
    previous = matter.responsible_lawyer_id
    matter.responsible_lawyer = lawyer
    matter.save(update_fields=["responsible_lawyer", "updated_at"])
    matter.team.add(lawyer)
    log_event(request, "matter.lawyer_assigned", matter, metadata={"from": previous, "to": lawyer.pk})
    notify(
        lawyer,
        tenant=matter.tenant,
        type=Notification.Type.MATTER,
        title=f"Assigned to {matter.matter_number}",
        body=matter.title,
        link=f"/matters/{matter.pk}",
    )
    return matter


@transaction.atomic
def open_matter(request, matter):
    matter = LegalMatter.objects.select_for_update().get(pk=matter.pk)
    if matter.status not in (M.INTAKE, M.CONFLICT_CHECK):
        raise WorkflowError("invalid_transition", f"Matter is already {matter.status}.")
    blockers = []
    latest = matter.conflict_checks.order_by("-created_at", "-id").first()
    if latest is None:
        blockers.append({"code": "conflict_check_missing", "message": "Run a conflict check first."})
    elif latest.status == ConflictCheck.Status.POTENTIAL_CONFLICT:
        blockers.append(
            {
                "code": "conflict_unresolved",
                "message": "The latest conflict check has unresolved hits.",
                "conflict_check": latest.pk,
            }
        )
    if not matter.responsible_lawyer_id:
        blockers.append({"code": "lawyer_missing", "message": "Assign a responsible lawyer first."})
    if blockers:
        raise WorkflowError("matter_open_blocked", "The matter cannot be opened.", {"missing": blockers})
    matter.status = M.OPEN
    matter.opened_at = timezone.now()
    matter.save(update_fields=["status", "opened_at", "updated_at"])
    log_event(request, "matter.opened", matter)
    notify_client(
        matter.client,
        type=Notification.Type.MATTER,
        title=f"Matter opened: {matter.matter_number}",
        body=matter.title,
        link="/portal/matters",
    )
    return matter


@transaction.atomic
def submit_matter_review(request, matter):
    if matter.status != M.OPEN:
        raise WorkflowError("invalid_transition", f"Only open matters can go to review (matter is {matter.status}).")
    matter.status = M.IN_REVIEW
    matter.save(update_fields=["status", "updated_at"])
    log_event(request, "matter.in_review", matter)
    return matter


@transaction.atomic
def close_matter(request, matter, closure_notes=""):
    matter = LegalMatter.objects.select_for_update().get(pk=matter.pk)
    if matter.status not in (M.OPEN, M.IN_REVIEW):
        raise WorkflowError("invalid_transition", f"Cannot close a matter that is {matter.status}.")
    blockers = []
    open_tasks = list(matter.tasks.exclude(status=MatterTask.Status.DONE).values("id", "title", "status"))
    if open_tasks:
        blockers.append(
            {"code": "open_tasks", "message": f"{len(open_tasks)} task(s) are not done.", "tasks": open_tasks}
        )
    pending = list(matter.approvals.exclude(status=Approval.Status.APPROVED).values("id", "title", "status"))
    if pending:
        blockers.append(
            {
                "code": "approvals_not_approved",
                "message": f"{len(pending)} approval(s) are not approved.",
                "approvals": pending,
            }
        )
    if blockers:
        raise WorkflowError("matter_close_blocked", "The matter cannot be closed.", {"missing": blockers})
    matter.status = M.CLOSED
    matter.closed_at = timezone.now()
    matter.closure_notes = closure_notes
    matter.save(update_fields=["status", "closed_at", "closure_notes", "updated_at"])
    log_event(request, "matter.closed", matter)
    notify_client(
        matter.client,
        type=Notification.Type.MATTER,
        title=f"Matter closed: {matter.matter_number}",
        link="/portal/matters",
    )
    return matter


@transaction.atomic
def archive_matter(request, matter):
    if matter.status != M.CLOSED:
        raise WorkflowError("invalid_transition", "Only closed matters can be archived.")
    matter.status = M.ARCHIVED
    matter.archived_at = timezone.now()
    matter.save(update_fields=["status", "archived_at", "updated_at"])
    log_event(request, "matter.archived", matter)
    return matter


# ------------------------------------------------------------------ tasks
T = MatterTask.Status
TASK_FLOW = {
    T.TODO: {T.IN_PROGRESS, T.DONE, T.IN_REVIEW},
    T.IN_PROGRESS: {T.TODO, T.IN_REVIEW, T.DONE},
    T.IN_REVIEW: {T.IN_PROGRESS},
    T.DONE: {T.IN_PROGRESS},
}


def ensure_can_edit_task(user, task):
    if user.role_id == roles.ASSISTANT and task.is_restricted:
        raise PermissionDenied("Assistants cannot update restricted tasks.")


@transaction.atomic
def transition_task(request, task, target):
    user = request.user
    ensure_can_edit_task(user, task)
    task = MatterTask.objects.select_for_update().get(pk=task.pk)
    if target not in TASK_FLOW.get(task.status, set()):
        raise WorkflowError(
            "invalid_transition",
            f"Task cannot move from {task.status} to {target}.",
            {"current_status": task.status, "allowed": sorted(TASK_FLOW.get(task.status, set()))},
        )
    if target == T.DONE and task.requires_review:
        raise WorkflowError(
            "review_required",
            "This task requires review: submit it for review; the reviewer " "marks it done by approving.",
            {"reviewer": task.reviewer_id},
        )
    if target == T.IN_REVIEW and not task.requires_review:
        raise WorkflowError("review_not_required", "This task does not require review; mark it done directly.")
    if target == T.IN_REVIEW and not task.reviewer_id:
        raise ValidationError({"reviewer": "Assign a reviewer before submitting for review."})
    previous = task.status
    task.status = target
    task.completed_at = timezone.now() if target == T.DONE else None
    task.save()
    log_event(request, f"task.{target}", task, metadata={"from": previous})
    if target == T.IN_REVIEW:
        notify(
            task.reviewer,
            tenant=task.tenant,
            type=Notification.Type.TASK,
            title=f"Review requested: {task.title}",
            link=f"/matters/{task.matter_id}",
        )
    return task


@transaction.atomic
def review_task(request, task, decision, comment=""):
    from .models import TaskComment

    user = request.user
    task = MatterTask.objects.select_for_update().get(pk=task.pk)
    if task.status != T.IN_REVIEW:
        raise WorkflowError("invalid_transition", f"Task is {task.status}, not in review.")
    if not (task.reviewer_id == user.pk or user.role_id == roles.FIRM_ADMIN):
        raise PermissionDenied("Only the assigned reviewer (or a firm admin) can review this task.")
    if decision == "approve":
        task.status, task.completed_at = T.DONE, timezone.now()
    elif decision == "reject":
        if not comment.strip():
            raise ValidationError({"comment": "A comment is required when sending a task back."})
        task.status, task.completed_at = T.IN_PROGRESS, None
    else:
        raise ValidationError({"decision": "Use approve or reject."})
    task.reviewed_at = timezone.now()
    task.save()
    if comment.strip():
        TaskComment.objects.create(tenant=task.tenant, task=task, author=user, body=f"[review {decision}] {comment}")
    log_event(request, f"task.review_{decision}d", task, metadata={"comment": comment})
    if task.assignee_id:
        notify(
            task.assignee,
            tenant=task.tenant,
            type=Notification.Type.TASK,
            title=f"Task review {decision}d: {task.title}",
            body=comment,
            link=f"/matters/{task.matter_id}",
        )
    return task


# ------------------------------------------------------------------ approvals
@transaction.atomic
def decide_approval(request, approval, decision, comment=""):
    from documents.models import Template

    user = request.user
    approval = Approval.objects.select_for_update(of=("self",)).select_related("template").get(pk=approval.pk)
    if approval.status != Approval.Status.PENDING:
        raise WorkflowError("invalid_transition", f"Approval is already {approval.status}.")
    if not (approval.approver_id == user.pk or user.role_id == roles.FIRM_ADMIN):
        raise PermissionDenied("Only the designated approver (or a firm admin) can decide.")
    if approval.requested_by_id == user.pk and user.role_id != roles.FIRM_ADMIN:
        raise PermissionDenied("You cannot approve your own request.")
    if decision == "reject" and not comment.strip():
        raise ValidationError({"comment": "A comment is required when rejecting."})
    approval.status = Approval.Status.APPROVED if decision == "approve" else Approval.Status.REJECTED
    approval.comment = comment
    approval.decided_at = timezone.now()
    if approval.approver_id is None:
        approval.approver = user
    approval.save()
    if approval.template_id:
        tpl = approval.template
        if tpl.status == Template.Status.IN_REVIEW:
            tpl.status = Template.Status.APPROVED if decision == "approve" else Template.Status.DRAFT
            tpl.save(update_fields=["status", "updated_at"])
            log_event(request, f"template.{tpl.status}", tpl, metadata={"approval": approval.pk})
    log_event(request, f"approval.{approval.status}", approval, metadata={"comment": comment})
    notify(
        approval.requested_by,
        tenant=approval.tenant,
        type=Notification.Type.APPROVAL,
        title=f"Approval {approval.status}: {approval.title or approval.pk}",
        body=comment,
    )
    return approval

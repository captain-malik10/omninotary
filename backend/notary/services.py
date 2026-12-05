from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from audit.services import log_event
from clients.services import has_valid_identity
from comms.models import Notification
from comms.services import notify_client
from core import roles
from core.adapters.esignature import get_esignature_adapter
from core.exceptions import WorkflowError

from .models import NotarialAct, NotaryJournalEntry, SignatureRecord


def build_snapshot(act):
    """Frozen copy of the act stored in the journal (corrections never overwrite it)."""
    return {
        "act_id": act.pk,
        "act_type": act.act_type,
        "status": act.status,
        "client": {"id": act.client_id, "name": act.client.display_name},
        "service": act.service.name if act.service_id else None,
        "notary": {"id": act.notary_id, "name": act.notary.full_name},
        "location": act.location,
        "mode": act.mode,
        "parties": act.parties,
        "evidence": [
            {"id": d.pk, "title": d.title, "category": d.category, "version": d.current_version_number}
            for d in act.evidence.all().order_by("pk")
        ],
        "identity_check": act.identity_check_id,
        "outcome": act.outcome,
        "appointment": act.appointment_id,
        "performed_at": act.performed_at.isoformat() if act.performed_at else None,
        "completed_at": act.completed_at.isoformat() if act.completed_at else None,
        "disclaimer": "Demo record — no legal validity is claimed.",
    }


def completion_blockers(act, user):
    """Every reason the act cannot be completed (empty list = OK)."""
    missing = []
    if act.status not in (NotarialAct.Status.DRAFT, NotarialAct.Status.IN_PROGRESS):
        missing.append({"code": "invalid_status", "message": f"Act is {act.status}."})

    valid, check = has_valid_identity(act.client)
    if act.identity_check_id:
        chk = act.identity_check
        chk.refresh_from_db()
        valid = (
            chk.client_id == act.client_id
            and chk.status == chk.Status.VERIFIED
            and (chk.expires_at is None or chk.expires_at > timezone.now())
        )
        check = chk
    if not valid:
        missing.append(
            {
                "code": "identity_not_verified",
                "message": "Client identity is not verified (status: " f"{check.status if check else 'none'}).",
                "identity_check": check.pk if check else None,
            }
        )

    if not (user.role_id == roles.NOTARY and user.tenant_id == act.tenant_id and user.is_active):
        missing.append(
            {"code": "not_authorized_notary", "message": "Only an active notary of this firm may complete acts."}
        )
    elif act.notary_id != user.pk:
        missing.append({"code": "not_assigned_notary", "message": "Only the act's assigned notary may complete it."})

    required = list((act.service.required_documents if act.service_id else []) or [])
    attached = set(act.evidence.filter(current_version_number__gt=0).values_list("category", flat=True))
    lacking = [c for c in required if c not in attached]
    if lacking:
        missing.append(
            {
                "code": "missing_required_documents",
                "message": f"Missing required evidence: {', '.join(lacking)}.",
                "categories": lacking,
            }
        )
    return missing


def complete_act(request, act):
    from clients.services import expire_stale_checks
    from scheduling.models import Appointment
    from scheduling.services import apply_transition

    user = request.user
    # Expiry is a fact independent of this attempt: persist it even if completion is refused below.
    expire_stale_checks(client=act.client)
    with transaction.atomic():
        act = (
            NotarialAct.objects.select_for_update(of=("self",))
            .select_related("client", "service", "notary", "tenant", "appointment", "identity_check")
            .get(pk=act.pk)
        )
        blockers = completion_blockers(act, user)
        if blockers:
            raise WorkflowError(
                "act_completion_blocked", "The notarial act cannot be completed.", {"missing": blockers}
            )
        now = timezone.now()
        act.status = NotarialAct.Status.COMPLETED
        act.completed_at = now
        act.performed_at = act.performed_at or now
        if not act.identity_check_id:
            act.identity_check = act.client.identity_checks.order_by("-created_at", "-id").first()
        act.save()

        entry = NotaryJournalEntry(
            tenant=act.tenant,
            act=act,
            entry_type=NotaryJournalEntry.EntryType.ORIGINAL,
            snapshot=build_snapshot(act),
            recorded_by=user,
            recorded_at=now,
        )
        entry.save()

        sig = get_esignature_adapter().sign(
            document_sha256="", signer_name=act.client.display_name, signer_role="signer"
        )
        SignatureRecord.objects.create(
            tenant=act.tenant,
            act=act,
            signer_name=act.client.display_name,
            signer_role="signer",
            signature_type=SignatureRecord.SignatureType.DEMO_ESIGNATURE,
            is_demo=True,
            legally_compliant=False,
            provider_reference=sig.reference,
            signed_at=now,
            metadata={"journal_reference": entry.reference, "adapter_message": sig.message},
        )
        if act.appointment_id and act.appointment.status in Appointment.BLOCKING_STATUSES:
            apply_transition(request, act.appointment, "complete", internal=True)
        log_event(request, "notarial_act.completed", act, metadata={"journal_reference": entry.reference})
        log_event(request, "journal_entry.recorded", entry, metadata={"reference": entry.reference})
    notify_client(
        act.client,
        type=Notification.Type.APPOINTMENT,
        title="Notarial act completed",
        body=f"Reference {entry.reference} (demo record — no legal validity).",
        link="/portal",
    )
    return act, entry


@transaction.atomic
def record_correction(request, act, reason, changes):
    user = request.user
    if not str(reason or "").strip():
        raise ValidationError({"reason": "A correction reason is required."})
    if not isinstance(changes, dict) or not changes:
        raise ValidationError({"changes": "Provide the corrected fields as an object."})
    if act.status != NotarialAct.Status.COMPLETED:
        raise WorkflowError("invalid_status", "Only completed acts have journal entries to correct.")
    if not (user.role_id == roles.FIRM_ADMIN or (user.role_id == roles.NOTARY and act.notary_id == user.pk)):
        raise PermissionDenied("Only the act's notary or a firm administrator can record corrections.")
    latest = act.journal_entries.order_by("-sequence_number").first()
    if latest is None:
        raise WorkflowError("no_journal_entry", "This act has no journal entry.")
    snapshot = dict(latest.snapshot)
    snapshot.update(changes)
    snapshot["corrected_fields"] = sorted(changes)
    entry = NotaryJournalEntry(
        tenant=act.tenant,
        act=act,
        entry_type=NotaryJournalEntry.EntryType.CORRECTION,
        supersedes=latest,
        snapshot=snapshot,
        correction_reason=reason,
        recorded_by=user,
    )
    entry.save()
    log_event(
        request,
        "journal_entry.corrected",
        entry,
        metadata={"supersedes": latest.reference, "fields": sorted(changes), "reason": reason},
    )
    return entry


@transaction.atomic
def set_act_status(request, act, target):
    allowed = {
        NotarialAct.Status.IN_PROGRESS: {NotarialAct.Status.DRAFT},
        NotarialAct.Status.CANCELLED: {NotarialAct.Status.DRAFT, NotarialAct.Status.IN_PROGRESS},
    }
    act = NotarialAct.objects.select_for_update().get(pk=act.pk)
    if act.status not in allowed.get(target, set()):
        raise WorkflowError(
            "invalid_transition", f"Cannot move act from {act.status} to {target}.", {"current_status": act.status}
        )
    act.status = target
    if target == NotarialAct.Status.IN_PROGRESS:
        act.performed_at = timezone.now()
    act.save()
    log_event(request, f"notarial_act.{target}", act)
    return act

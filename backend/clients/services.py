from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from audit.services import log_event
from comms.models import Notification
from comms.services import notify_client
from core.adapters.identity import get_identity_adapter
from core.exceptions import WorkflowError

from .models import Client, IdentityCheck

DEFAULT_ID_VALIDITY_DAYS = 365


def mask_id_number(value):
    """Store only a masked ID (PDF §8). Synthetic demo IDs keep their DEMO-ID- prefix so they stay recognisable."""
    value = str(value or "").strip()
    if not value:
        return ""
    prefix = ""
    if value.upper().startswith("DEMO-ID-"):
        prefix, value = "DEMO-ID-", value[8:]
    keep = value[-4:]
    return f"{prefix}{'*' * max(len(value) - 4, 0)}{keep}"


def expire_stale_checks(tenant=None, client=None):
    """Verified checks past expires_at become expired (and client status follows)."""
    qs = IdentityCheck.objects.filter(
        status=IdentityCheck.Status.VERIFIED, expires_at__isnull=False, expires_at__lte=timezone.now()
    )
    if tenant is not None:
        qs = qs.filter(tenant=tenant)
    if client is not None:
        qs = qs.filter(client=client)
    client_ids = list(qs.values_list("client_id", flat=True).distinct())
    if client_ids:
        qs.update(status=IdentityCheck.Status.EXPIRED, updated_at=timezone.now())
        for c in Client.objects.filter(pk__in=client_ids):
            sync_identification_status(c)
    return len(client_ids)


def latest_identity_check(client):
    return client.identity_checks.order_by("-created_at", "-id").first()


def sync_identification_status(client):
    """Client.identification_status mirrors the latest IdentityCheck (effective status)."""
    check = latest_identity_check(client)
    if check is None:
        status = Client.IdentificationStatus.UNVERIFIED
    elif check.status == IdentityCheck.Status.VERIFIED and check.expires_at and check.expires_at <= timezone.now():
        status = Client.IdentificationStatus.EXPIRED
    else:
        status = check.status
    if client.identification_status != status:
        client.identification_status = status
        client.save(update_fields=["identification_status", "updated_at"])
    return status


def has_valid_identity(client):
    expire_stale_checks(client=client)
    check = latest_identity_check(client)
    return bool(
        check
        and check.status == IdentityCheck.Status.VERIFIED
        and (check.expires_at is None or check.expires_at > timezone.now())
    ), check


@transaction.atomic
def create_identity_check(request, *, client, id_type, id_number, evidence_document=None, evidence_file=None):
    from documents.models import Document
    from documents.services import create_document

    if evidence_file is not None:
        evidence_document, _ = create_document(
            request,
            tenant=client.tenant,
            uploaded=evidence_file,
            title=f"ID evidence — {client.full_name}",
            category=Document.Category.IDENTITY,
            client=client,
            is_sensitive=True,
            visibility=Document.Visibility.STAFF_ONLY,
            tags=["identity"],
        )
    if evidence_document is not None and evidence_document.client_id not in (None, client.pk):
        raise ValidationError({"evidence_document": "Evidence document belongs to another client."})
    check = IdentityCheck.objects.create(
        tenant=client.tenant,
        client=client,
        id_type=id_type,
        id_number_masked=mask_id_number(id_number),
        evidence_document=evidence_document,
        status=IdentityCheck.Status.PENDING,
    )
    sync_identification_status(client)
    log_event(request, "identity_check.submitted", check, metadata={"id_type": id_type})
    return check


@transaction.atomic
def review_identity_check(request, check, *, decision, rejection_reason="", expires_at=None):
    check = IdentityCheck.objects.select_for_update(of=("self",)).select_related("client", "tenant").get(pk=check.pk)
    if check.status != IdentityCheck.Status.PENDING:
        raise WorkflowError(
            "invalid_transition", f"Identity check is already {check.status}.", {"current_status": check.status}
        )
    now = timezone.now()
    validity = int(
        (check.tenant.jurisdiction_settings or {}).get("identity_check_validity_days", DEFAULT_ID_VALIDITY_DAYS)
    )
    check.reviewer = request.user
    check.reviewed_at = now

    if decision == "simulate":
        result = get_identity_adapter().verify(
            id_type=check.id_type, id_number=check.id_number_masked, full_name=check.client.full_name
        )
        check.method = IdentityCheck.Method.DEMO_SIMULATED
        check.is_demo = True
        check.provider_reference = result.reference
        decision = "verify" if result.success else "reject"
        rejection_reason = rejection_reason or result.message
    else:
        check.method = IdentityCheck.Method.MANUAL

    if decision == "verify":
        check.status = IdentityCheck.Status.VERIFIED
        check.expires_at = expires_at or now + timedelta(days=validity)
        check.rejection_reason = ""
        if check.expires_at <= now:
            raise ValidationError({"expires_at": "Expiry must be in the future."})
    elif decision == "reject":
        if not str(rejection_reason).strip():
            raise ValidationError({"rejection_reason": "A rejection reason is required."})
        check.status = IdentityCheck.Status.REJECTED
        check.rejection_reason = rejection_reason
    else:
        raise ValidationError({"decision": "Must be one of verify, reject, simulate."})
    check.save()
    sync_identification_status(check.client)
    log_event(
        request, f"identity_check.{check.status}", check, metadata={"method": check.method, "is_demo": check.is_demo}
    )
    notify_client(
        check.client,
        type=Notification.Type.IDENTITY,
        title=f"Identity check {check.get_status_display().lower()}",
        body=check.rejection_reason if check.status == IdentityCheck.Status.REJECTED else "",
        link="/portal",
    )
    return check

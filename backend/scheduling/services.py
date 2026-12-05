from datetime import timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from audit.services import log_event
from comms.models import Notification
from comms.services import notify, notify_client, notify_roles
from core import roles
from core.exceptions import WorkflowError

from .models import Appointment, Availability

S = Appointment.Status

# action -> (allowed source statuses, target status)
TRANSITIONS = {
    "confirm": ({S.REQUESTED, S.RETURNED_FOR_EVIDENCE}, S.CONFIRMED),
    "reschedule": ({S.REQUESTED, S.CONFIRMED, S.RESCHEDULED, S.RETURNED_FOR_EVIDENCE}, S.RESCHEDULED),
    "cancel": ({S.REQUESTED, S.CONFIRMED, S.RESCHEDULED, S.RETURNED_FOR_EVIDENCE}, S.CANCELLED),
    "reject": ({S.REQUESTED, S.RETURNED_FOR_EVIDENCE}, S.REJECTED),
    "return_for_evidence": ({S.REQUESTED, S.CONFIRMED, S.RESCHEDULED}, S.RETURNED_FOR_EVIDENCE),
    "complete": ({S.CONFIRMED, S.RESCHEDULED}, S.COMPLETED),
}
REASON_REQUIRED = {"reschedule", "cancel", "reject", "return_for_evidence"}
STATUS_TO_ACTION = {target: action for action, (_, target) in TRANSITIONS.items()}
CLIENT_ACTIONS = {"cancel"}


def _tz_for(appointment_or_office):
    office = getattr(appointment_or_office, "office", appointment_or_office)
    name = getattr(office, "timezone", None) or settings.TIME_ZONE
    try:
        return ZoneInfo(name)
    except Exception:
        return ZoneInfo(settings.TIME_ZONE)


def check_availability(notary, start_at, end_at, office=None):
    """The slot must fit entirely inside one of the notary's Availability windows (local office time)."""
    tz = _tz_for(office) if office else ZoneInfo(settings.TIME_ZONE)
    ls, le = start_at.astimezone(tz), end_at.astimezone(tz)
    if ls.date() != le.date():
        raise WorkflowError("outside_availability", "Appointments must start and end on the same day.")
    qs = Availability.objects.filter(
        notary=notary, weekday=ls.weekday(), start_time__lte=ls.time(), end_time__gte=le.time()
    )
    if office is not None:
        qs = qs.filter(office=office)
    if not qs.exists():
        raise WorkflowError(
            "outside_availability",
            f"{notary.full_name} is not available {ls:%A %Y-%m-%d %H:%M}–{le:%H:%M}.",
            {"notary": notary.pk, "weekday": ls.weekday(), "start": ls.isoformat(), "end": le.isoformat()},
        )


def find_conflicts(notary, start_at, end_at, exclude_pk=None):
    qs = Appointment.objects.filter(
        notary=notary, status__in=Appointment.BLOCKING_STATUSES, start_at__lt=end_at, end_at__gt=start_at
    )
    if exclude_pk:
        qs = qs.exclude(pk=exclude_pk)
    return list(qs.values_list("pk", flat=True))


def _double_booking(conflicts=None):
    return WorkflowError(
        "double_booking",
        "The notary already has a confirmed appointment in this time slot.",
        {"conflicting_appointments": conflicts or []},
    )


def _validate_notary(notary, tenant):
    if notary is None:
        raise ValidationError({"notary": "A notary must be assigned."})
    if notary.tenant_id != tenant.pk or notary.role_id != roles.NOTARY or not notary.is_active:
        raise ValidationError({"notary": "Must be an active notary of this firm."})


def create_appointment(
    request, *, tenant, client, service, start_at, mode=Appointment.Mode.IN_PERSON, office=None, notes="", notary=None
):
    if not service.is_active or service.tenant_id != tenant.pk:
        raise ValidationError({"service": "Service is not available."})
    if mode == Appointment.Mode.REMOTE_DEMO and not (tenant.jurisdiction_settings or {}).get(
        "remote_notarization_allowed", False
    ):
        # Jurisdiction-dependent (PDF §3): remote mode only where the firm's jurisdiction settings allow it (D76).
        raise WorkflowError(
            "remote_notarization_not_allowed",
            "Remote appointments are not allowed in this firm's jurisdiction. Please book an in-person appointment.",
            {"mode": mode, "setting": "jurisdiction_settings.remote_notarization_allowed"},
        )
    if service.modes and mode not in service.modes:
        raise ValidationError({"mode": f"Mode '{mode}' is not offered for this service ({', '.join(service.modes)})."})
    if start_at <= timezone.now():
        raise ValidationError({"start_at": "Requested time must be in the future."})
    if office is not None and office.tenant_id != tenant.pk:
        raise ValidationError({"office": "Unknown office."})
    if notary is not None:
        _validate_notary(notary, tenant)
    user = getattr(request, "user", None)
    appt = Appointment.objects.create(
        tenant=tenant,
        client=client,
        service=service,
        office=office,
        notary=notary,
        mode=mode,
        start_at=start_at,
        end_at=start_at + timedelta(minutes=service.duration_minutes),
        status=S.REQUESTED,
        fee=service.base_price,
        notes=notes,
        requested_by=user if user is not None and user.is_authenticated else None,
    )
    log_event(
        request,
        "appointment.requested",
        appt,
        tenant=tenant,
        metadata={"service": service.name, "start_at": appt.start_at.isoformat(), "mode": mode},
    )
    notify_roles(
        tenant,
        [roles.FIRM_ADMIN, roles.ASSISTANT],
        type=Notification.Type.APPOINTMENT,
        title=f"New appointment request: {service.name}",
        body=f"{client} — {appt.start_at:%Y-%m-%d %H:%M}",
        link=f"/appointments/{appt.pk}",
    )
    notify_client(
        client,
        type=Notification.Type.APPOINTMENT,
        title="Appointment request received",
        body=f"{service.name} — {timezone.localtime(appt.start_at):%Y-%m-%d %H:%M}",
        link="/portal/appointments",
    )
    return appt


def apply_transition(request, appointment, action, data=None, internal=False):
    """Apply a status transition through the transition map. Invalid transitions → 409 invalid_transition.
    `complete` is internal only (set when the notarial act is completed)."""
    data = data or {}
    if action not in TRANSITIONS or (action == "complete" and not internal):
        allowed = [a for a in TRANSITIONS if a != "complete"]
        raise ValidationError({"action": f"Unknown action. Use one of: {', '.join(allowed)}."})
    user = request.user
    if user.role_id == roles.CLIENT and action not in CLIENT_ACTIONS:
        raise PermissionDenied("Clients may only cancel their own appointments.")
    if not internal and user.role_id not in (*roles.SCHEDULING_ROLES, roles.CLIENT, roles.PLATFORM_ADMIN):
        raise PermissionDenied("Only scheduling staff (firm admin, assistant, notary) can change appointments.")
    reason = (data.get("status_reason") or "").strip()
    if action in REASON_REQUIRED and not reason:
        raise ValidationError({"status_reason": f"A reason is required to {action.replace('_', ' ')}."})

    try:
        with transaction.atomic():
            appt = (
                Appointment.objects.select_for_update(of=("self",))
                .select_related("tenant", "client", "service", "notary", "office")
                .get(pk=appointment.pk)
            )
            sources, target = TRANSITIONS[action]
            if appt.status not in sources:
                raise WorkflowError(
                    "invalid_transition",
                    f"Cannot {action.replace('_', ' ')} an appointment that is {appt.status}.",
                    {"current_status": appt.status, "action": action, "allowed_from": sorted(sources)},
                )
            previous = appt.status

            if "notary" in data and data["notary"] is not None:
                appt.notary = data["notary"]
            if "office" in data and data["office"] is not None:
                appt.office = data["office"]
            if data.get("fee") is not None:
                appt.fee = data["fee"]
            new_start = data.get("start_at")
            if new_start:
                appt.start_at = new_start
                appt.end_at = data.get("end_at") or new_start + timedelta(minutes=appt.service.duration_minutes)
            elif data.get("end_at"):
                appt.end_at = data["end_at"]

            if action in ("confirm", "reschedule"):
                _validate_notary(appt.notary, appt.tenant)
                if action == "confirm" and appt.fee is None:
                    raise ValidationError({"fee": "A fee is required to confirm."})
                if action == "reschedule" and not new_start:
                    raise ValidationError({"start_at": "New start time is required to reschedule."})
                if appt.end_at <= appt.start_at:
                    raise ValidationError({"end_at": "End must be after start."})
                if appt.start_at <= timezone.now():
                    raise ValidationError({"start_at": "Appointment time must be in the future."})
                check_availability(appt.notary, appt.start_at, appt.end_at, appt.office)
                conflicts = find_conflicts(appt.notary, appt.start_at, appt.end_at, exclude_pk=appt.pk)
                if conflicts:
                    raise _double_booking(conflicts)
                if action == "confirm":
                    appt.confirmed_by, appt.confirmed_at = user, timezone.now()
                appt.reminder_sent_at = None

            appt.status = target
            appt.status_reason = reason if action in REASON_REQUIRED else (reason or "")
            if data.get("notes"):
                appt.notes = data["notes"]
            try:
                with transaction.atomic():  # savepoint so the DB exclusion constraint error is catchable
                    appt.save()
            except IntegrityError as exc:
                if "appointment_no_notary_overlap" in str(exc):
                    raise _double_booking()
                raise
            log_event(
                request,
                f"appointment.{target}",
                appt,
                metadata={
                    "from": previous,
                    "to": target,
                    "reason": appt.status_reason,
                    "start_at": appt.start_at.isoformat(),
                    "notary": appt.notary_id,
                },
            )
    except IntegrityError as exc:  # pragma: no cover - race fallback
        if "appointment_no_notary_overlap" in str(exc):
            raise _double_booking()
        raise

    when = timezone.localtime(appt.start_at).strftime("%Y-%m-%d %H:%M")
    notify_client(
        appt.client,
        type=Notification.Type.APPOINTMENT,
        title=f"Appointment {appt.get_status_display().lower()}",
        body=f"{appt.service.name} — {when}" + (f". Reason: {appt.status_reason}" if appt.status_reason else ""),
        link="/portal/appointments",
    )
    if action in EMAIL_ACTIONS and appt.client.email:
        _email_client(appt, action)
    if appt.notary_id and action in ("confirm", "reschedule", "cancel"):
        notify(
            appt.notary,
            tenant=appt.tenant,
            type=Notification.Type.APPOINTMENT,
            title=f"Appointment {appt.get_status_display().lower()}: {appt.client}",
            body=when,
            link=f"/appointments/{appt.pk}",
        )
    return appt


EMAIL_ACTIONS = {"confirm", "reschedule", "cancel", "reject", "return_for_evidence"}


def _email_client(appt, action):
    """Branded email to the client on status changes (in addition to the in-app notification)."""
    from core.emails import frontend_url, send_branded_email

    when = timezone.localtime(appt.start_at).strftime("%A %d %B %Y, %H:%M")
    heading = {
        "confirm": "Your appointment is confirmed",
        "reschedule": "Your appointment was rescheduled",
        "cancel": "Your appointment was cancelled",
        "reject": "Your appointment request was declined",
        "return_for_evidence": "More documents are needed",
    }[action]
    paragraphs = [f"Hello {appt.client.full_name},"]
    if action in ("confirm", "reschedule"):
        paragraphs.append("Please bring the documents listed below and arrive 10 minutes early.")
    if appt.status_reason:
        paragraphs.append(f"Note from the office: {appt.status_reason}")
    details = {
        "Service": appt.service.name,
        "When": when,
        "Office": appt.office.name if appt.office_id else "—",
        "Notary": appt.notary.full_name if appt.notary_id else "to be assigned",
        "Fee": f"{appt.fee} USD" if appt.fee is not None else "—",
    }
    if appt.service.required_documents:
        details["Bring"] = ", ".join(d.replace("_", " ") for d in appt.service.required_documents)
    send_branded_email(
        appt.client.email,
        heading,
        heading,
        paragraphs,
        details=details,
        action_url=frontend_url("/portal/bookings"),
        action_label="View in client portal",
    )


def free_slots(notary, date, duration_minutes, office=None, step_minutes=30):
    """Compute free start times for a notary on a date (local time), used by booking UIs."""
    from datetime import datetime

    tz = _tz_for(office) if office else ZoneInfo(settings.TIME_ZONE)
    windows = Availability.objects.filter(notary=notary, weekday=date.weekday())
    if office is not None:
        windows = windows.filter(office=office)
    slots = []
    for w in windows:
        cur = datetime.combine(date, w.start_time, tzinfo=tz)
        end_window = datetime.combine(date, w.end_time, tzinfo=tz)
        while cur + timedelta(minutes=duration_minutes) <= end_window:
            end = cur + timedelta(minutes=duration_minutes)
            if cur > timezone.now() and not find_conflicts(notary, cur, end):
                slots.append({"start_at": cur.isoformat(), "end_at": end.isoformat(), "office": w.office_id})
            cur += timedelta(minutes=step_minutes)
    return slots

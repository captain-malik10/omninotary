from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from audit.services import log_event
from core import roles
from core.adapters.sms import get_sms_adapter
from core.emails import frontend_url, send_branded_email

from .models import Message, Notification


def notify(user, *, tenant, type, title, body="", link="", channel=Notification.Channel.IN_APP):
    """Create an in-app notification (and, for sms_demo, 'send' through the demo SMS adapter which only logs)."""
    if user is None or not user.is_active:
        return None
    is_demo = channel != Notification.Channel.IN_APP
    if channel == Notification.Channel.SMS_DEMO:
        get_sms_adapter().send(to=user.phone or user.email, body=f"{title}: {body}")
    return Notification.objects.create(
        tenant=tenant,
        user=user,
        type=type,
        title=title[:255],
        body=body,
        link=link,
        channel=channel,
        is_demo=is_demo,
        sent_at=timezone.now(),
    )


def notify_client(client, **kwargs):
    """Notify the client's portal user (if the client has portal access)."""
    if client is not None and client.portal_user_id:
        return notify(client.portal_user, tenant=client.tenant, **kwargs)
    return None


def notify_roles(tenant, role_codes, **kwargs):
    from accounts.models import User

    for user in User.objects.filter(tenant=tenant, role_id__in=role_codes, is_active=True):
        notify(user, tenant=tenant, **kwargs)


def post_message(
    request, *, tenant, client, sender, body, matter=None, appointment=None, is_internal=False, attachment=None
):
    if sender.role_id == roles.CLIENT:
        is_internal = False
    msg = Message.objects.create(
        tenant=tenant,
        client=client,
        sender=sender,
        body=body,
        matter=matter,
        appointment=appointment,
        is_internal=is_internal,
        attachment=attachment,
    )
    log_event(request, "message.sent", msg, metadata={"internal": is_internal})
    if sender.role_id == roles.CLIENT:
        recipients = []
        if matter and matter.responsible_lawyer_id:
            recipients.append(matter.responsible_lawyer)
        if appointment and appointment.notary_id:
            recipients.append(appointment.notary)
        if recipients:
            for r in recipients:
                notify(
                    r,
                    tenant=tenant,
                    type=Notification.Type.MESSAGE,
                    title=f"New message from {client}",
                    body=body[:200],
                    link=f"/clients/{client.pk}/messages",
                )
        else:
            notify_roles(
                tenant,
                [roles.FIRM_ADMIN, roles.ASSISTANT],
                type=Notification.Type.MESSAGE,
                title=f"New message from {client}",
                body=body[:200],
                link=f"/clients/{client.pk}/messages",
            )
    elif not is_internal:
        notify_client(
            client, type=Notification.Type.MESSAGE, title="New secure message", body=body[:200], link="/portal/messages"
        )
    return msg


@transaction.atomic
def send_reminders(now=None):
    """Appointment reminders (within 24h) and deadline reminders (within remind_days_before).
    Goes through the DEMO SMS adapter (logs only) plus an in-app notification. Idempotent via reminder_sent_at."""
    from matters.models import Deadline
    from scheduling.models import Appointment

    now = now or timezone.now()
    counts = {"appointments": 0, "deadlines": 0}

    appts = (
        Appointment.objects.select_for_update(skip_locked=True, of=("self",))
        .filter(
            status__in=Appointment.BLOCKING_STATUSES,
            reminder_sent_at__isnull=True,
            start_at__gt=now,
            start_at__lte=now + timedelta(hours=24),
        )
        .select_related("client", "client__portal_user", "notary", "service", "tenant")
    )
    for a in appts:
        text = f"{a.service.name} on {timezone.localtime(a.start_at):%Y-%m-%d %H:%M}"
        notify_client(
            a.client,
            type=Notification.Type.REMINDER,
            title="Appointment reminder",
            body=text,
            link="/portal/appointments",
            channel=Notification.Channel.SMS_DEMO,
        )
        if a.notary_id:
            notify(
                a.notary,
                tenant=a.tenant,
                type=Notification.Type.REMINDER,
                title="Appointment reminder",
                body=f"{a.client} — {text}",
                link=f"/appointments/{a.pk}",
                channel=Notification.Channel.SMS_DEMO,
            )
        if a.client.email:
            send_branded_email(
                a.client.email,
                "Appointment reminder",
                "Reminder: your appointment is coming up",
                [f"Hello {a.client.full_name},", "This is a reminder of your upcoming appointment."],
                details={
                    "Service": a.service.name,
                    "When": timezone.localtime(a.start_at).strftime("%A %d %B %Y, %H:%M"),
                },
                action_url=frontend_url("/portal/bookings"),
                action_label="View booking",
            )
        a.reminder_sent_at = now
        a.save(update_fields=["reminder_sent_at", "updated_at"])
        log_event(None, "appointment.reminder_sent", a)
        counts["appointments"] += 1

    deadlines = (
        Deadline.objects.select_for_update(skip_locked=True, of=("self",))
        .filter(status=Deadline.Status.PENDING, reminder_sent_at__isnull=True, due_at__gt=now)
        .select_related("matter", "matter__responsible_lawyer", "assigned_to", "tenant")
    )
    for d in deadlines:
        if d.due_at - timedelta(days=d.remind_days_before) > now:
            continue
        targets = {u for u in (d.assigned_to, d.matter.responsible_lawyer) if u is not None}
        for u in targets:
            notify(
                u,
                tenant=d.tenant,
                type=Notification.Type.DEADLINE,
                title=f"Deadline: {d.title}",
                body=f"{d.matter.matter_number} due {timezone.localtime(d.due_at):%Y-%m-%d %H:%M}",
                link=f"/matters/{d.matter_id}",
                channel=Notification.Channel.SMS_DEMO,
            )
        send_branded_email(
            [u.email for u in targets],
            f"Deadline: {d.title}",
            f"Deadline approaching: {d.title}",
            [f"Matter {d.matter.matter_number} — {d.matter.title}."],
            details={"Due": timezone.localtime(d.due_at).strftime("%A %d %B %Y, %H:%M"), "Kind": d.get_kind_display()},
            action_url=frontend_url(f"/matters/{d.matter_id}"),
            action_label="Open matter",
        )
        d.reminder_sent_at = now
        d.save(update_fields=["reminder_sent_at", "updated_at"])
        log_event(None, "deadline.reminder_sent", d)
        counts["deadlines"] += 1
    return counts

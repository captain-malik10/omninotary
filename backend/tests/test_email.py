import re
from datetime import timedelta

import pytest
from django.core import mail
from django.core.management import call_command
from django.utils import timezone

from comms.services import send_reminders
from scheduling.models import Appointment

from .conftest import api, future_slot

pytestmark = pytest.mark.django_db


def _html(msg):
    return next(body for body, mime in msg.alternatives if mime == "text/html")


def test_invitation_email_is_branded_html_and_text(firm_a):
    r = api(firm_a.admin).post("/api/auth/invite", {"email": "new.notary@example.com", "role": "notary"}, format="json")
    assert r.status_code == 201
    assert len(mail.outbox) == 1
    msg = mail.outbox[0]
    assert msg.to == ["new.notary@example.com"]
    assert msg.subject.startswith("[OmniNotary]") and "invited" in msg.subject
    assert "/accept-invite?token=" in msg.body and "Notary" in msg.body
    html = _html(msg)
    assert "Accept invitation" in html and "OmniNotary" in html and "no legal validity" in html
    assert re.search(r'href="[^"]*/accept-invite\?token=', html)


def test_password_reset_email_is_branded(firm_a):
    api().post("/api/auth/password-reset", {"email": firm_a.lawyer.email}, format="json")
    assert len(mail.outbox) == 1
    msg = mail.outbox[0]
    assert msg.to == [firm_a.lawyer.email] and "Password reset" in msg.subject
    assert "/reset-password?uid=" in msg.body
    assert "Choose a new password" in _html(msg)


def test_appointment_confirmation_emails_the_client(firm_a):
    appt = (
        api(firm_a.client_user)
        .post(
            "/api/appointments",
            {
                "service": firm_a.affidavit.pk,
                "office": firm_a.office.pk,
                "start_at": future_slot(days=3, hour=9).isoformat(),
            },
            format="json",
        )
        .data["id"]
    )
    mail.outbox.clear()
    r = api(firm_a.assistant).patch(
        f"/api/appointments/{appt}", {"action": "confirm", "notary": firm_a.notary.pk, "fee": "30"}, format="json"
    )
    assert r.status_code == 200
    assert [m.to for m in mail.outbox] == [[firm_a.client.email]]
    assert "confirmed" in mail.outbox[0].subject and "Affidavit" in mail.outbox[0].body


def test_reminder_sends_email_and_demo_sms(firm_a):
    soon = timezone.now() + timedelta(hours=2)
    Appointment.objects.create(
        tenant=firm_a.tenant,
        client=firm_a.client,
        service=firm_a.affidavit,
        notary=firm_a.notary,
        office=firm_a.office,
        status="confirmed",
        fee=10,
        start_at=soon,
        end_at=soon + timedelta(minutes=30),
    )
    assert send_reminders()["appointments"] == 1
    assert any("reminder" in m.subject.lower() for m in mail.outbox)


def test_send_test_email_command(capsys):
    call_command("send_test_email", "someone@example.com")
    assert len(mail.outbox) == 1 and mail.outbox[0].to == ["someone@example.com"]
    assert "Email delivery works" in _html(mail.outbox[0])

"""Branded transactional emails (HTML + plain text). Delivery uses settings.EMAIL_BACKEND (console by default, SMTP via .env).

Email failures never break a business workflow: they are logged and the action continues (notifications are best-effort).
"""

import logging
from html import escape

from django.conf import settings
from django.core.mail import EmailMultiAlternatives

logger = logging.getLogger(__name__)

NAVY, BLUE, BLUE_DARK = "#060B14", "#00AEFF", "#0047B8"
DISCLAIMER = (
    "Demo environment — no legal validity is claimed. Identity checks, SMS, payments and e-signatures are simulated."
)


def _html(heading, paragraphs, action_url=None, action_label=None, details=None):
    rows = "".join(
        f'<tr><td style="padding:4px 12px 4px 0;color:#64748b">{escape(k)}</td>'
        f'<td style="padding:4px 0;color:#0f172a;font-weight:600">{escape(str(v))}</td></tr>'
        for k, v in (details or {}).items()
    )
    body = "".join(f'<p style="margin:0 0 14px;line-height:1.55">{escape(p)}</p>' for p in paragraphs)
    button = (
        (
            f'<p style="margin:22px 0"><a href="{escape(action_url)}" style="background:{BLUE_DARK};color:#ffffff;'
            f'text-decoration:none;padding:11px 20px;border-radius:8px;font-weight:600;display:inline-block">'
            f'{escape(action_label or "Open")}</a></p>'
            f'<p style="font-size:12px;color:#64748b;word-break:break-all">If the button does not work, open: '
            f'{escape(action_url)}</p>'
        )
        if action_url
        else ""
    )
    table = f'<table role="presentation" style="margin:6px 0 16px;font-size:14px">{rows}</table>' if rows else ""
    return f"""<!doctype html><html><body style="margin:0;background:#f1f5f9;font-family:Inter,Segoe UI,Arial,sans-serif;color:#1e293b">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f1f5f9;padding:24px 0"><tr><td align="center">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" style="max-width:600px;width:100%;background:#ffffff;border-radius:12px;overflow:hidden">
<tr><td style="background:{NAVY};padding:18px 28px">
  <span style="font-family:Poppins,Arial,sans-serif;font-size:20px;font-weight:700;color:#ffffff">Omni<span style="color:{BLUE}">Notary</span></span>
  <span style="display:block;font-size:11px;letter-spacing:2px;text-transform:uppercase;color:{BLUE};margin-top:2px">Notary &amp; Legal Services · OmniTeckno</span>
</td></tr>
<tr><td style="padding:28px">
  <h1 style="font-family:Poppins,Arial,sans-serif;font-size:20px;margin:0 0 16px;color:#0f172a">{escape(heading)}</h1>
  {body}{table}{button}
</td></tr>
<tr><td style="background:#fef3c7;color:#78350f;font-size:12px;padding:12px 28px">{escape(DISCLAIMER)}</td></tr>
</table></td></tr></table></body></html>"""


def _text(heading, paragraphs, action_url=None, action_label=None, details=None):
    lines = [heading, "=" * len(heading), ""] + list(paragraphs)
    if details:
        lines += [""] + [f"{k}: {v}" for k, v in details.items()]
    if action_url:
        lines += ["", f"{action_label or 'Open'}: {action_url}"]
    lines += ["", "--", "OmniNotary & Legal Services (OmniTeckno)", DISCLAIMER]
    return "\n".join(lines)


def send_branded_email(
    to, subject, heading, paragraphs, *, action_url=None, action_label=None, details=None, fail_silently=True
):
    """Send one HTML + text email. Returns 1 if sent, 0 otherwise."""
    recipients = [to] if isinstance(to, str) else [t for t in to if t]
    if not recipients:
        return 0
    msg = EmailMultiAlternatives(
        subject=f"[OmniNotary] {subject}",
        body=_text(heading, paragraphs, action_url, action_label, details),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=recipients,
    )
    msg.attach_alternative(_html(heading, paragraphs, action_url, action_label, details), "text/html")
    try:
        return msg.send(fail_silently=False)
    except Exception:
        logger.exception("Email '%s' to %s failed", subject, recipients)
        if not fail_silently:
            raise
        return 0


def frontend_url(path=""):
    return f"{settings.FRONTEND_URL.rstrip('/')}{path}"

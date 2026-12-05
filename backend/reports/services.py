from datetime import datetime, time, timedelta

from django.conf import settings
from django.db.models import Count, Q, Sum
from django.utils import timezone

from accounts.models import User
from billing.models import Payment
from clients.models import IdentityCheck
from core import roles
from matters.models import LegalMatter, MatterTask
from notary.models import NotarialAct
from scheduling.models import Appointment


def _range(date_from, date_to):
    """Default window: last 30 days → next 30 days (so the dashboard also shows the upcoming calendar)."""
    tz = timezone.get_current_timezone()
    now = timezone.now()
    end = datetime.combine(date_to, time.max, tzinfo=tz) if date_to else now + timedelta(days=30)
    start = datetime.combine(date_from, time.min, tzinfo=tz) if date_from else now - timedelta(days=30)
    return start, end


def _scoped(qs, tenant_id):
    return qs.filter(tenant_id=tenant_id) if tenant_id else qs


REVENUE_ROLES = (roles.PLATFORM_ADMIN, roles.FIRM_ADMIN, roles.LAWYER)


def can_see_revenue(user):
    return getattr(user, "role_id", None) in REVENUE_ROLES


def overview(tenant_id=None, date_from=None, date_to=None, include_revenue=True):
    """Dashboard metrics. Revenue is included only for platform_admin, firm_admin and lawyer (DECISIONS D53)."""
    data = _overview(tenant_id, date_from, date_to)
    data["revenue_visible"] = include_revenue
    if not include_revenue:
        data.pop("revenue", None)
    return data


def _overview(tenant_id=None, date_from=None, date_to=None):
    """Dashboard metrics for one tenant (or all tenants for platform_admin when tenant_id is None)."""
    start, end = _range(date_from, date_to)
    today = timezone.localdate()

    appts = _scoped(Appointment.objects.filter(start_at__gte=start, start_at__lte=end), tenant_id)
    by_status = {s: 0 for s, _ in Appointment.Status.choices}
    by_status.update({r["status"]: r["n"] for r in appts.values("status").annotate(n=Count("id"))})

    pending_ids = _scoped(IdentityCheck.objects.filter(status=IdentityCheck.Status.PENDING), tenant_id)

    matters = _scoped(LegalMatter.objects.all(), tenant_id)
    matters_by_status = {s: 0 for s, _ in LegalMatter.Status.choices}
    matters_by_status.update({r["status"]: r["n"] for r in matters.values("status").annotate(n=Count("id"))})

    pays = _scoped(
        Payment.objects.filter(status=Payment.Status.SUCCEEDED, paid_at__gte=start, paid_at__lte=end), tenant_id
    )
    paid = pays.filter(kind=Payment.Kind.PAYMENT).aggregate(s=Sum("amount"))["s"] or 0
    refunded = pays.filter(kind=Payment.Kind.REFUND).aggregate(s=Sum("amount"))["s"] or 0

    overdue = _scoped(MatterTask.objects.exclude(status=MatterTask.Status.DONE).filter(due_date__lt=today), tenant_id)

    acts = _scoped(
        NotarialAct.objects.filter(status=NotarialAct.Status.COMPLETED, completed_at__gte=start, completed_at__lte=end),
        tenant_id,
    )
    acts_by_type = {r["act_type"]: r["n"] for r in acts.values("act_type").annotate(n=Count("id"))}

    staff = _scoped(User.objects.filter(role_id__in=roles.STAFF_ROLES, is_active=True), tenant_id)
    workload = []
    for u in staff.annotate(
        upcoming_appointments=Count(
            "notary_appointments",
            filter=Q(
                notary_appointments__status__in=Appointment.BLOCKING_STATUSES,
                notary_appointments__start_at__gte=timezone.now(),
            ),
            distinct=True,
        ),
        open_tasks=Count("assigned_tasks", filter=~Q(assigned_tasks__status=MatterTask.Status.DONE), distinct=True),
        open_matters=Count(
            "responsible_matters",
            filter=Q(responsible_matters__status__in=[LegalMatter.Status.OPEN, LegalMatter.Status.IN_REVIEW]),
            distinct=True,
        ),
    ).order_by("full_name"):
        workload.append(
            {
                "user": u.pk,
                "name": u.full_name,
                "role": u.role_id,
                "upcoming_appointments": u.upcoming_appointments,
                "open_tasks": u.open_tasks,
                "open_matters": u.open_matters,
            }
        )

    currency = "USD"
    if tenant_id:
        from accounts.models import Tenant

        t = Tenant.objects.filter(pk=tenant_id).first()
        currency = (t.jurisdiction_settings or {}).get("currency", "USD") if t else "USD"

    return {
        "period": {"from": start.isoformat(), "to": end.isoformat()},
        "appointments": {"total": sum(by_status.values()), "by_status": by_status},
        "pending_verifications": pending_ids.count(),
        "matters": {
            "open": matters_by_status[LegalMatter.Status.OPEN] + matters_by_status[LegalMatter.Status.IN_REVIEW],
            "by_status": matters_by_status,
        },
        "revenue": {
            "currency": currency,
            "paid": str(paid),
            "refunded": str(refunded),
            "net": str(paid - refunded),
            "test_mode": True,
        },
        "overdue_tasks": overdue.count(),
        "notarial_acts": {"completed": acts.count(), "by_type": acts_by_type},
        "workload": workload,
        "alerts": _alerts(tenant_id, pending_ids.count(), overdue.count()),
        "timezone": settings.TIME_ZONE,
    }


def _alerts(tenant_id, pending, overdue):
    alerts = []
    if pending:
        alerts.append({"level": "warning", "message": f"{pending} identity check(s) awaiting review."})
    if overdue:
        alerts.append({"level": "danger", "message": f"{overdue} task(s) are overdue."})
    req = _scoped(Appointment.objects.filter(status=Appointment.Status.REQUESTED), tenant_id).count()
    if req:
        alerts.append({"level": "info", "message": f"{req} appointment request(s) need confirmation."})
    return alerts


def export_rows(data):
    """Flatten the overview into (section, metric, value) rows for CSV."""
    rows = [("period", "from", data["period"]["from"]), ("period", "to", data["period"]["to"])]
    for k, v in data["appointments"]["by_status"].items():
        rows.append(("appointments", k, v))
    rows.append(("appointments", "total", data["appointments"]["total"]))
    rows.append(("identity", "pending_verifications", data["pending_verifications"]))
    for k, v in data["matters"]["by_status"].items():
        rows.append(("matters", k, v))
    if "revenue" in data:
        for k in ("paid", "refunded", "net"):
            rows.append(("revenue", f"{k}_{data['revenue']['currency']}", data["revenue"][k]))
    rows.append(("tasks", "overdue", data["overdue_tasks"]))
    rows.append(("notarial_acts", "completed", data["notarial_acts"]["completed"]))
    for k, v in data["notarial_acts"]["by_type"].items():
        rows.append(("notarial_acts", k, v))
    for w in data["workload"]:
        for k in ("upcoming_appointments", "open_tasks", "open_matters"):
            rows.append((f"workload:{w['name']}", k, w[k]))
    return rows

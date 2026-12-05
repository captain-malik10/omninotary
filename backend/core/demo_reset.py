"""Removal of the synthetic demo tenants (used by `reset_demo` and `seed_demo --reset`).

Safety model (DECISIONS D54):
- refuses unless settings.ALLOW_DEMO_RESET is True;
- touches ONLY tenants whose slug is in DEMO_TENANT_SLUGS plus the demo platform admin account;
- the journal trigger allows DELETE only while `SET LOCAL omninotary.demo_reset = 'on'` is active, which lasts until
  the end of this single transaction; UPDATE/TRUNCATE on the journal stay impossible;
- all deferred FK constraints are checked before commit (SET CONSTRAINTS ALL IMMEDIATE).
"""

import shutil
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import connection, transaction

DEMO_TENANT_SLUGS = ("benadir", "horizon")
DEMO_PLATFORM_ADMIN_EMAIL = "platform.admin@example.com"


def _tenant_owned_models():
    for model in apps.get_models():
        if model._meta.label == "accounts.Tenant" or model._meta.proxy or not model._meta.managed:
            continue
        if any(getattr(f, "name", None) == "tenant" and f.is_relation for f in model._meta.get_fields()):
            yield model


def reset_demo_data(log=print):
    if not getattr(settings, "ALLOW_DEMO_RESET", False):
        raise ImproperlyConfigured("Demo reset is disabled. Set ALLOW_DEMO_RESET=True in the environment.")
    from accounts.models import Tenant, User

    tenant_ids = list(Tenant.objects.filter(slug__in=DEMO_TENANT_SLUGS).values_list("pk", flat=True))
    user_ids = list(User.objects.filter(tenant_id__in=tenant_ids).values_list("pk", flat=True))
    user_ids += list(User.objects.filter(email__iexact=DEMO_PLATFORM_ADMIN_EMAIL).values_list("pk", flat=True))
    if not tenant_ids and not user_ids:
        log("No demo data found.")
        return {"tenants": 0}

    deleted = {}
    with transaction.atomic(), connection.cursor() as cur:
        cur.execute("SET LOCAL omninotary.demo_reset = 'on'")
        qn = connection.ops.quote_name
        for model in _tenant_owned_models():
            table = qn(model._meta.db_table)
            for m2m in model._meta.many_to_many:
                through = m2m.remote_field.through._meta
                src = qn(m2m.m2m_column_name())
                cur.execute(
                    f"DELETE FROM {qn(through.db_table)} WHERE {src} IN "
                    f"(SELECT id FROM {table} WHERE tenant_id = ANY(%s))",
                    [tenant_ids],
                )
        # Audit events of the demo tenants or written by demo users
        cur.execute(
            "DELETE FROM audit_auditevent WHERE tenant_id = ANY(%s) OR actor_id = ANY(%s)", [tenant_ids, user_ids]
        )
        # JWT tokens of demo users
        cur.execute(
            "DELETE FROM token_blacklist_blacklistedtoken WHERE token_id IN "
            "(SELECT id FROM token_blacklist_outstandingtoken WHERE user_id = ANY(%s))",
            [user_ids],
        )
        cur.execute("DELETE FROM token_blacklist_outstandingtoken WHERE user_id = ANY(%s)", [user_ids])
        cur.execute("DELETE FROM django_admin_log WHERE user_id = ANY(%s)", [user_ids])
        for model in _tenant_owned_models():
            if model._meta.label == "accounts.User":
                continue
            cur.execute(f"DELETE FROM {qn(model._meta.db_table)} WHERE tenant_id = ANY(%s)", [tenant_ids])
            deleted[model._meta.label] = cur.rowcount
        cur.execute("DELETE FROM accounts_user_groups WHERE user_id = ANY(%s)", [user_ids])
        cur.execute("DELETE FROM accounts_user_user_permissions WHERE user_id = ANY(%s)", [user_ids])
        cur.execute("DELETE FROM accounts_user WHERE id = ANY(%s)", [user_ids])
        deleted["accounts.User"] = cur.rowcount
        cur.execute("DELETE FROM accounts_tenant WHERE id = ANY(%s)", [tenant_ids])
        deleted["accounts.Tenant"] = cur.rowcount
        # File bytes kept in the database (FILE_STORAGE=database, D79): same tenants/<id>/ prefix as on disk
        if tenant_ids:
            cur.execute(
                "DELETE FROM core_storedfile WHERE name LIKE ANY(%s)", [[f"tenants/{tid}/%" for tid in tenant_ids]]
            )
            deleted["core.StoredFile"] = cur.rowcount
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")  # surface any FK problem now, not at commit
        cur.execute("SET LOCAL omninotary.demo_reset = 'off'")

        def _remove_media():
            root = Path(settings.MEDIA_ROOT) / "tenants"
            for tid in tenant_ids:
                shutil.rmtree(root / str(tid), ignore_errors=True)

        transaction.on_commit(_remove_media)

    from audit.services import log_event

    log_event(
        None, "demo.reset", metadata={"tenants": DEMO_TENANT_SLUGS, "rows": {k: v for k, v in deleted.items() if v}}
    )
    log(
        f"Demo data removed: {sum(deleted.values())} rows "
        f"({deleted.get('accounts.Tenant', 0)} tenants, {deleted.get('accounts.User', 0)} users)."
    )
    return deleted

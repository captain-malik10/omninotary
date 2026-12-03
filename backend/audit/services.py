import logging

from .models import AuditEvent

logger = logging.getLogger(__name__)


def _client_ip(request):
    if request is None:
        return None
    fwd = request.META.get("HTTP_X_FORWARDED_FOR")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def log_event(request, action, obj=None, metadata=None, *, actor=None, tenant=None):
    """Record an audit event. Call on EVERY state change.

    request  — DRF/Django request (may be None for system jobs)
    action   — dotted lowercase verb, e.g. "appointment.confirmed"
    obj      — the model instance affected (optional)
    metadata — JSON-serialisable dict with extra context (never secrets / full ID numbers)
    actor / tenant — override when request.user is not the actor (e.g. login before auth, registration)
    """
    user = actor
    if user is None and request is not None:
        user = getattr(request, "user", None)
    if user is not None and not getattr(user, "is_authenticated", False):
        user = None  # anonymous (public endpoints) → no actor

    if tenant is None:
        tenant = getattr(obj, "tenant", None) if obj is not None else None
        if tenant is None and user is not None:
            tenant = getattr(user, "tenant", None)
    # obj may itself be a Tenant
    if tenant is None and obj is not None and obj.__class__.__name__ == "Tenant":
        tenant = obj

    try:
        return AuditEvent.objects.create(
            tenant=tenant,
            actor=user,
            actor_email=getattr(user, "email", "") or "",
            actor_role=getattr(user, "role_id", "") or "",
            action=action,
            object_type=obj._meta.label if obj is not None else "",
            object_id=str(obj.pk) if obj is not None and obj.pk is not None else "",
            object_repr=str(obj)[:255] if obj is not None else "",
            metadata=metadata or {},
            ip_address=_client_ip(request),
            user_agent=(request.META.get("HTTP_USER_AGENT", "")[:255] if request is not None else ""),
        )
    except Exception:  # audit failures must be visible but never mask the business error path
        logger.exception("Failed to write audit event %s", action)
        raise

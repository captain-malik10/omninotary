"""Sensitive-matter visibility (PDF §3 "only authorized staff may access sensitive matter files"; DECISIONS D77).

A matter with is_sensitive=True — and everything hanging off it (parties, conflict checks, tasks, task comments,
deadlines, approvals, messages) — is visible only to firm_admin / platform_admin, the responsible lawyer and the matter
team. Documents use the equivalent rule in documents.services.visible_documents. Clients never use these staff
endpoints; they see their own non-internal messages through the portal.
"""

from django.db.models import Q

from core import roles

from .models import LegalMatter

UNRESTRICTED = (roles.FIRM_ADMIN, roles.PLATFORM_ADMIN)


def matter_visibility_q(user, prefix=""):
    """Q for LegalMatter rows (or related rows via `prefix`, e.g. "matter__") this user may see."""
    return (
        ~Q(**{f"{prefix}is_sensitive": True})
        | Q(**{f"{prefix}responsible_lawyer": user})
        | Q(**{f"{prefix}team": user})
    )


def visible_matters(user, qs=None):
    qs = LegalMatter.objects.all() if qs is None else qs
    if getattr(user, "role_id", None) in UNRESTRICTED:
        return qs
    return qs.filter(matter_visibility_q(user)).distinct()


def restrict_to_visible_matters(user, qs, field="matter"):
    """Filter rows linked to a matter through `field`; rows without a matter (null) stay visible."""
    if getattr(user, "role_id", None) in UNRESTRICTED:
        return qs
    allowed = visible_matters(user).values("pk")
    return qs.filter(Q(**{f"{field}__isnull": True}) | Q(**{f"{field}__in": allowed}))


class SensitiveMatterScopeMixin:
    """ViewSet mixin (put BEFORE TenantScopedViewSetMixin): applies the sensitive-matter rule on top of tenant scoping.
    matter_field = None means the queryset is LegalMatter itself."""

    matter_field: str | None = "matter"

    def get_queryset(self):
        qs = super().get_queryset()
        if getattr(self, "swagger_fake_view", False) or not self.request.user.is_authenticated:
            return qs
        if self.matter_field is None:
            return visible_matters(self.request.user, qs)
        return restrict_to_visible_matters(self.request.user, qs, self.matter_field)

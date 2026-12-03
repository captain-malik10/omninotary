from rest_framework.permissions import BasePermission

from core import roles


def user_role(user):
    if not user or not user.is_authenticated:
        return None
    return getattr(user, "role_id", None)


class _RolePermission(BasePermission):
    allowed: set = set()
    allow_platform_admin = True

    def has_permission(self, request, view):
        role = user_role(request.user)
        if role is None:
            return False
        if self.allow_platform_admin and role == roles.PLATFORM_ADMIN:
            return True
        return role in self.allowed


class IsPlatformAdmin(_RolePermission):
    allowed = {roles.PLATFORM_ADMIN}


class IsFirmAdmin(_RolePermission):
    allowed = {roles.FIRM_ADMIN}


class IsNotary(_RolePermission):
    allowed = {roles.NOTARY}


class IsLawyer(_RolePermission):
    allowed = {roles.LAWYER}


class IsStaff(_RolePermission):
    """Any firm employee (firm_admin, notary, lawyer, assistant); platform_admin also passes."""

    allowed = roles.STAFF_ROLES


class IsClient(_RolePermission):
    allowed = {roles.CLIENT}
    allow_platform_admin = False


def HasAnyRole(*role_codes, allow_platform_admin=True):
    """Factory: permission_classes = [HasAnyRole("notary", "firm_admin")]."""

    return type(
        f"HasAnyRole_{'_'.join(role_codes)}",
        (_RolePermission,),
        {"allowed": set(role_codes), "allow_platform_admin": allow_platform_admin},
    )


class IsSameTenant(BasePermission):
    """Object-level guard: object must belong to the requesting user's tenant (platform_admin bypasses)."""

    def has_object_permission(self, request, view, obj):
        if user_role(request.user) == roles.PLATFORM_ADMIN:
            return True
        tenant_id = getattr(obj, "tenant_id", None)
        return tenant_id is not None and tenant_id == getattr(request.user, "tenant_id", None)

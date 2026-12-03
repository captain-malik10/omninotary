from rest_framework import serializers
from rest_framework.relations import ManyRelatedField, PrimaryKeyRelatedField

from core import roles


def _has_tenant_field(model):
    return any(getattr(f, "name", None) == "tenant" for f in model._meta.get_fields())


class TenantModelSerializer(serializers.ModelSerializer):
    """ModelSerializer that
    - makes `tenant` read-only (it is always assigned server-side), and
    - restricts every writable FK / M2M whose target model is tenant-owned to the request's tenant,
      so ids from another firm fail validation with "object does not exist" (tenant isolation on writes).
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "tenant" in self.fields:
            self.fields["tenant"] = serializers.PrimaryKeyRelatedField(read_only=True)
        tenant = self.context.get("tenant")
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if tenant is None and user is not None and getattr(user, "role_id", None) == roles.PLATFORM_ADMIN:
            return  # platform admin without ?tenant: no restriction (read paths)
        tenant_id = getattr(tenant, "pk", None) or getattr(user, "tenant_id", None)
        for field in self.fields.values():
            rel = field.child_relation if isinstance(field, ManyRelatedField) else field
            if isinstance(rel, PrimaryKeyRelatedField) and not rel.read_only and rel.queryset is not None:
                if _has_tenant_field(rel.queryset.model):
                    rel.queryset = rel.queryset.filter(tenant_id=tenant_id)


class UserSummarySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    full_name = serializers.CharField()
    email = serializers.EmailField()
    role = serializers.CharField(source="role_id")

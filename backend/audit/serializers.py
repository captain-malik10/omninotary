from rest_framework import serializers

from .models import AuditEvent


class AuditEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditEvent
        fields = [
            "id",
            "tenant",
            "actor",
            "actor_email",
            "actor_role",
            "action",
            "object_type",
            "object_id",
            "object_repr",
            "metadata",
            "ip_address",
            "created_at",
        ]
        read_only_fields = fields

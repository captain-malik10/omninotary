from rest_framework import serializers

from core.serializers import TenantModelSerializer

from .models import Message, Notification


class MessageSerializer(TenantModelSerializer):
    sender_name = serializers.CharField(source="sender.full_name", read_only=True)
    sender_role = serializers.CharField(source="sender.role_id", read_only=True)

    class Meta:
        model = Message
        fields = [
            "id",
            "tenant",
            "client",
            "matter",
            "appointment",
            "sender",
            "sender_name",
            "sender_role",
            "body",
            "is_internal",
            "attachment",
            "read_at",
            "created_at",
        ]
        read_only_fields = ["sender", "read_at"]

    def validate(self, attrs):
        client = attrs.get("client")
        for f in ("matter", "appointment"):
            obj = attrs.get(f)
            if obj is not None and client is not None and obj.client_id != client.pk:
                raise serializers.ValidationError({f: f"The {f} belongs to another client."})
        att = attrs.get("attachment")
        if att is not None and att.client_id not in (None, getattr(client, "pk", None)):
            raise serializers.ValidationError({"attachment": "Attachment belongs to another client."})
        return attrs


class ClientMessageSerializer(serializers.ModelSerializer):
    sender_name = serializers.CharField(source="sender.full_name", read_only=True)
    from_me = serializers.SerializerMethodField()

    class Meta:
        model = Message
        fields = [
            "id",
            "matter",
            "appointment",
            "sender_name",
            "from_me",
            "body",
            "attachment",
            "read_at",
            "created_at",
        ]
        read_only_fields = ["sender_name", "read_at"]

    def get_from_me(self, obj) -> bool:
        request = self.context.get("request")
        return bool(request and obj.sender_id == request.user.pk)


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ["id", "type", "title", "body", "link", "channel", "is_demo", "sent_at", "read_at", "created_at"]
        read_only_fields = fields

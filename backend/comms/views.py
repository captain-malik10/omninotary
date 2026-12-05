from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from audit.services import log_event
from core.mixins import TenantScopedViewSetMixin
from core.permissions import IsStaff
from matters.access import SensitiveMatterScopeMixin

from . import services
from .models import Message, Notification
from .serializers import MessageSerializer, NotificationSerializer


class MessageViewSet(
    SensitiveMatterScopeMixin,
    TenantScopedViewSetMixin,
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Staff side of secure messaging (clients use /api/portal/messages). is_internal = staff-only note."""

    queryset = Message.objects.select_related("sender", "client")
    serializer_class = MessageSerializer
    permission_classes = [IsStaff]
    filterset_fields = ["client", "matter", "appointment", "is_internal"]
    ordering_fields = ["created_at"]

    def create(self, request, *args, **kwargs):
        s = self.get_serializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        msg = services.post_message(
            request,
            tenant=self.get_request_tenant(),
            client=d["client"],
            sender=request.user,
            body=d["body"],
            matter=d.get("matter"),
            appointment=d.get("appointment"),
            is_internal=d.get("is_internal", False),
            attachment=d.get("attachment"),
        )
        return Response(self.get_serializer(msg).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=None, responses={200: MessageSerializer})
    @action(detail=True, methods=["post"])
    def read(self, request, pk=None):
        msg = self.get_object()
        if msg.read_at is None and msg.sender_id != request.user.pk:
            msg.read_at = timezone.now()
            msg.save(update_fields=["read_at", "updated_at"])
            log_event(request, "message.read", msg)
        return Response(self.get_serializer(msg).data)


class NotificationViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Every user sees only their own notifications."""

    serializer_class = NotificationSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["type", "channel"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Notification.objects.none()
        qs = Notification.objects.filter(user=self.request.user)
        unread = self.request.query_params.get("unread")
        if unread in ("1", "true"):
            qs = qs.filter(read_at__isnull=True)
        return qs

    @extend_schema(request=None, responses={200: NotificationSerializer})
    @action(detail=True, methods=["post"])
    def read(self, request, pk=None):
        n = self.get_object()
        if n.read_at is None:
            n.read_at = timezone.now()
            n.save(update_fields=["read_at", "updated_at"])
        return Response(self.get_serializer(n).data)

    @extend_schema(request=None, responses={200: dict})
    @action(detail=False, methods=["post"], url_path="read-all")
    def read_all(self, request):
        count = self.get_queryset().filter(read_at__isnull=True).update(read_at=timezone.now())
        return Response({"marked_read": count})

    @extend_schema(responses={200: dict})
    @action(detail=False, methods=["get"], url_path="unread-count")
    def unread_count(self, request):
        return Response({"unread": Notification.objects.filter(user=request.user, read_at__isnull=True).count()})

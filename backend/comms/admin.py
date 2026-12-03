from django.contrib import admin

from .models import Message, Notification


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("id", "client", "sender", "is_internal", "created_at")
    list_filter = ("tenant", "is_internal")


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("title", "user", "type", "channel", "sent_at", "read_at")
    list_filter = ("tenant", "type", "channel")

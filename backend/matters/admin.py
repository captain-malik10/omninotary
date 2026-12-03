from django.contrib import admin

from .models import Approval, ConflictCheck, Deadline, LegalMatter, MatterParty, MatterTask, TaskComment


class MatterPartyInline(admin.TabularInline):
    model = MatterParty
    extra = 0


@admin.register(LegalMatter)
class LegalMatterAdmin(admin.ModelAdmin):
    list_display = ("matter_number", "title", "category", "client", "responsible_lawyer", "status")
    list_filter = ("tenant", "status", "category")
    search_fields = ("matter_number", "title", "client__full_name")
    inlines = [MatterPartyInline]


@admin.register(MatterParty)
class MatterPartyAdmin(admin.ModelAdmin):
    list_display = ("name", "role", "organization", "matter")
    search_fields = ("name", "organization")


@admin.register(ConflictCheck)
class ConflictCheckAdmin(admin.ModelAdmin):
    list_display = ("id", "matter", "status", "checked_by", "created_at")
    list_filter = ("tenant", "status")


class TaskCommentInline(admin.TabularInline):
    model = TaskComment
    extra = 0


@admin.register(MatterTask)
class MatterTaskAdmin(admin.ModelAdmin):
    list_display = ("title", "matter", "assignee", "priority", "due_date", "status", "requires_review")
    list_filter = ("tenant", "status", "priority")
    search_fields = ("title",)
    inlines = [TaskCommentInline]


@admin.register(Deadline)
class DeadlineAdmin(admin.ModelAdmin):
    list_display = ("title", "matter", "kind", "due_at", "status")
    list_filter = ("tenant", "status", "kind")


@admin.register(Approval)
class ApprovalAdmin(admin.ModelAdmin):
    list_display = ("id", "matter", "document", "template", "approver", "status", "decided_at")
    list_filter = ("tenant", "status")

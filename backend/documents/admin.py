from django.contrib import admin

from .models import Document, DocumentRequest, DocumentVersion, Template


class DocumentVersionInline(admin.TabularInline):
    model = DocumentVersion
    extra = 0
    readonly_fields = ("version_number", "file", "size_bytes", "mime_type", "sha256", "uploaded_by", "change_note")
    can_delete = False


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "client", "matter", "visibility", "is_sensitive", "current_version_number")
    list_filter = ("tenant", "category", "visibility", "is_sensitive")
    search_fields = ("title",)
    inlines = [DocumentVersionInline]


@admin.register(DocumentVersion)
class DocumentVersionAdmin(admin.ModelAdmin):
    list_display = ("document", "version_number", "mime_type", "size_bytes", "sha256", "created_at")


@admin.register(Template)
class TemplateAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "status", "version", "tenant")
    list_filter = ("tenant", "category", "status")


@admin.register(DocumentRequest)
class DocumentRequestAdmin(admin.ModelAdmin):
    list_display = ("title", "client", "status", "due_date")
    list_filter = ("tenant", "status")

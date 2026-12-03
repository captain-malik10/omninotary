from django.contrib import admin

from .models import JournalSequence, NotarialAct, NotaryJournalEntry, SignatureRecord


@admin.register(NotarialAct)
class NotarialActAdmin(admin.ModelAdmin):
    list_display = ("id", "act_type", "client", "notary", "status", "mode", "completed_at")
    list_filter = ("tenant", "status", "act_type", "mode")
    filter_horizontal = ("evidence",)


@admin.register(NotaryJournalEntry)
class NotaryJournalEntryAdmin(admin.ModelAdmin):
    """Read-only: the journal is append-only (model guards + DB trigger)."""

    list_display = ("reference", "act", "entry_type", "supersedes", "recorded_by", "recorded_at")
    list_filter = ("tenant", "entry_type")
    search_fields = ("reference",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(JournalSequence)
class JournalSequenceAdmin(admin.ModelAdmin):
    list_display = ("tenant", "year", "last_number")
    readonly_fields = ("tenant", "year", "last_number")


@admin.register(SignatureRecord)
class SignatureRecordAdmin(admin.ModelAdmin):
    list_display = ("signer_name", "signer_role", "signature_type", "is_demo", "legally_compliant", "signed_at")
    list_filter = ("tenant", "signature_type", "is_demo", "legally_compliant")

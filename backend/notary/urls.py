from core.routers import OptionalSlashRouter

from .views import NotarialActViewSet, NotaryJournalEntryViewSet, SignatureRecordViewSet

router = OptionalSlashRouter()
router.register("notarial-acts", NotarialActViewSet, basename="notarial-act")
router.register("journal-entries", NotaryJournalEntryViewSet, basename="journal-entry")
router.register("signature-records", SignatureRecordViewSet, basename="signature-record")

urlpatterns = router.urls

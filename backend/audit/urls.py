from core.routers import OptionalSlashRouter

from .views import AuditEventViewSet

router = OptionalSlashRouter()
router.register("audit-events", AuditEventViewSet, basename="audit-event")

urlpatterns = router.urls

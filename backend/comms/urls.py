from core.routers import OptionalSlashRouter

from .views import MessageViewSet, NotificationViewSet

router = OptionalSlashRouter()
router.register("messages", MessageViewSet, basename="message")
router.register("notifications", NotificationViewSet, basename="notification")

urlpatterns = router.urls

from core.routers import OptionalSlashRouter

from .views import ClientConsentViewSet, ClientViewSet, IdentityCheckViewSet

router = OptionalSlashRouter()
router.register("clients", ClientViewSet, basename="client")
router.register("consents", ClientConsentViewSet, basename="consent")
router.register("identity-checks", IdentityCheckViewSet, basename="identity-check")

urlpatterns = router.urls

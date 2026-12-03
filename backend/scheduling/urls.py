from core.routers import OptionalSlashRouter

from .views import AppointmentViewSet, AvailabilityViewSet, ServiceViewSet

router = OptionalSlashRouter()
router.register("services", ServiceViewSet, basename="service")
router.register("availabilities", AvailabilityViewSet, basename="availability")
router.register("appointments", AppointmentViewSet, basename="appointment")

urlpatterns = router.urls

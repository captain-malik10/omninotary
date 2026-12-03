from core.routers import OptionalSlashRouter

from .views import InvoiceViewSet, PaymentViewSet

router = OptionalSlashRouter()
router.register("invoices", InvoiceViewSet, basename="invoice")
router.register("payments", PaymentViewSet, basename="payment")

urlpatterns = router.urls

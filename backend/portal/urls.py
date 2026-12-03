from django.urls import re_path
from core.routers import OptionalSlashRouter

from comms.views import NotificationViewSet

from . import views

router = OptionalSlashRouter()
router.register("appointments", views.PortalAppointmentViewSet, basename="portal-appointment")
router.register("matters", views.PortalMatterViewSet, basename="portal-matter")
router.register("invoices", views.PortalInvoiceViewSet, basename="portal-invoice")
router.register("documents", views.PortalDocumentViewSet, basename="portal-document")
router.register("document-requests", views.PortalDocumentRequestViewSet, basename="portal-document-request")
router.register("messages", views.PortalMessageViewSet, basename="portal-message")
router.register("identity-checks", views.PortalIdentityCheckViewSet, basename="portal-identity-check")
router.register("notifications", NotificationViewSet, basename="portal-notification")

# Mounted at /api/portal/
urlpatterns = [
    re_path(r"^me/?$", views.PortalProfileView.as_view(), name="portal-me"),
    re_path(r"^consents/?$", views.PortalConsentView.as_view(), name="portal-consents"),
    re_path(r"^timeline/?$", views.PortalTimelineView.as_view(), name="portal-timeline"),
] + router.urls

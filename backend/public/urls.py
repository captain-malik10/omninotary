from django.urls import re_path

from .views import PublicAppointmentRequestView, PublicServicesView, PublicSlotsView, PublicTenantView

urlpatterns = [
    re_path(r"^public/(?P<tenant_slug>[-\w]+)/?$", PublicTenantView.as_view(), name="public-tenant"),
    re_path(r"^public/(?P<tenant_slug>[-\w]+)/services/?$", PublicServicesView.as_view(), name="public-services"),
    re_path(r"^public/(?P<tenant_slug>[-\w]+)/slots/?$", PublicSlotsView.as_view(), name="public-slots"),
    re_path(
        r"^public/(?P<tenant_slug>[-\w]+)/appointment-requests/?$",
        PublicAppointmentRequestView.as_view(),
        name="public-appointment-requests",
    ),
]

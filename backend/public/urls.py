from django.urls import re_path

from .views import PublicAppointmentRequestView, PublicServicesView, PublicTenantView

urlpatterns = [
    re_path(r"^public/(?P<tenant_slug>[-\w]+)/?$", PublicTenantView.as_view(), name="public-tenant"),
    re_path(r"^public/(?P<tenant_slug>[-\w]+)/services/?$", PublicServicesView.as_view(), name="public-services"),
    re_path(r"^public/(?P<tenant_slug>[-\w]+)/appointment-requests/?$", PublicAppointmentRequestView.as_view(),
            name="public-appointment-requests"),
]

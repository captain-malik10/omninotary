from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

# NOTE: media files are never served publicly; downloads go through /api/files/<signed-token> (5-minute links).
urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/auth/", include("accounts.urls")),
    path("api/portal/", include("portal.urls")),
    path("api/", include("public.urls")),
    path("api/", include("accounts.api_urls")),
    path("api/", include("audit.urls")),
    path("api/", include("clients.urls")),
    path("api/", include("scheduling.urls")),
    path("api/", include("notary.urls")),
    path("api/", include("matters.urls")),
    path("api/", include("documents.urls")),
    path("api/", include("billing.urls")),
    path("api/", include("comms.urls")),
    path("api/", include("reports.urls")),
]

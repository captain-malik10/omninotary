from django.urls import path

from core.routers import OptionalSlashRouter

from . import views

router = OptionalSlashRouter()
router.register("documents", views.DocumentViewSet, basename="document")
router.register("templates", views.TemplateViewSet, basename="template")
router.register("document-requests", views.DocumentRequestViewSet, basename="document-request")

urlpatterns = [
    path("files/<str:token>", views.SignedFileView.as_view(), name="document-file"),
] + router.urls

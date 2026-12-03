from core.routers import OptionalSlashRouter

from .admin_views import OfficeViewSet, RoleViewSet, TenantViewSet, UserViewSet

router = OptionalSlashRouter()
router.register("tenants", TenantViewSet, basename="tenant")
router.register("offices", OfficeViewSet, basename="office")
router.register("users", UserViewSet, basename="user")
router.register("roles", RoleViewSet, basename="role")

urlpatterns = router.urls

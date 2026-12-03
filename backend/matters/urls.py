from core.routers import OptionalSlashRouter

from . import views

router = OptionalSlashRouter()
router.register("matters", views.LegalMatterViewSet, basename="matter")
router.register("matter-parties", views.MatterPartyViewSet, basename="matter-party")
router.register("conflict-checks", views.ConflictCheckViewSet, basename="conflict-check")
router.register("tasks", views.MatterTaskViewSet, basename="task")
router.register("task-comments", views.TaskCommentViewSet, basename="task-comment")
router.register("deadlines", views.DeadlineViewSet, basename="deadline")
router.register("approvals", views.ApprovalViewSet, basename="approval")

urlpatterns = router.urls

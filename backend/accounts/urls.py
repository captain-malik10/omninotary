from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter(trailing_slash="/?")
router.register("invitations", views.InvitationViewSet, basename="invitation")

# Mounted at /api/auth/
urlpatterns = [
    path("login", views.LoginView.as_view(), name="auth-login"),
    path("refresh", views.RefreshView.as_view(), name="auth-refresh"),
    path("logout", views.LogoutView.as_view(), name="auth-logout"),
    path("me", views.MeView.as_view(), name="auth-me"),
    path("register", views.RegisterView.as_view(), name="auth-register"),
    path("invite", views.InvitationViewSet.as_view({"post": "create"}), name="auth-invite"),
    path("accept-invite", views.AcceptInviteView.as_view(), name="auth-accept-invite"),
    path("password-reset", views.PasswordResetRequestView.as_view(), name="auth-password-reset"),
    path("password-reset/confirm", views.PasswordResetConfirmView.as_view(), name="auth-password-reset-confirm"),
] + router.urls

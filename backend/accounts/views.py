from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.db import transaction
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from drf_spectacular.utils import extend_schema
from rest_framework import generics, mixins, permissions, status, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

from audit.services import log_event
from core import roles
from core.emails import send_branded_email
from core.exceptions import error_response
from core.permissions import IsFirmAdmin
from core.throttles import LoginRateThrottle

from .models import Invitation, User
from .serializers import (
    AcceptInviteSerializer,
    InvitationSerializer,
    LoginSerializer,
    LogoutSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    RegisterSerializer,
    UpdateProfileSerializer,
    UserProfileSerializer,
)


def _token_payload(user):
    refresh = RefreshToken.for_user(user)
    refresh["role"] = user.role_id
    refresh["tenant"] = user.tenant_id
    return {"access": str(refresh.access_token), "refresh": str(refresh), "user": UserProfileSerializer(user).data}


class LoginView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = [LoginRateThrottle]

    @extend_schema(
        summary="Login — returns JWT access/refresh + profile (PDF §6)", request=LoginSerializer, responses={200: dict}
    )
    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={"request": request})
        if not serializer.is_valid():
            log_event(request, "auth.login_failed", metadata={"email": request.data.get("email", "")})
            return error_response(
                "invalid_credentials", "Invalid email or password.", http_status=status.HTTP_401_UNAUTHORIZED
            )
        user = serializer.validated_data["user"]
        user.last_login = timezone.now()
        user.save(update_fields=["last_login"])
        log_event(request, "auth.login", user, actor=user)
        return Response(_token_payload(user))


class RefreshView(TokenRefreshView):
    throttle_classes = [LoginRateThrottle]


class LogoutView(APIView):
    @extend_schema(request=LogoutSerializer, responses={205: None})
    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            token = RefreshToken(serializer.validated_data["refresh"])
            if str(token.get("user_id")) != str(request.user.pk):
                return error_response("invalid_token", "Token does not belong to the current user.")
            token.blacklist()
        except TokenError:
            return error_response("invalid_token", "Refresh token is invalid or already revoked.")
        log_event(request, "auth.logout", request.user)
        return Response(status=status.HTTP_205_RESET_CONTENT)


class MeView(generics.RetrieveUpdateAPIView):
    def get_object(self):
        return User.objects.select_related("tenant", "office", "role").get(pk=self.request.user.pk)

    def get_serializer_class(self):
        return UpdateProfileSerializer if self.request.method in ("PUT", "PATCH") else UserProfileSerializer

    def perform_update(self, serializer):
        user = serializer.save()
        log_event(self.request, "user.profile_updated", user, metadata={"fields": list(serializer.validated_data)})

    def update(self, request, *args, **kwargs):
        super().update(request, *args, **kwargs)
        return Response(UserProfileSerializer(self.get_object()).data)


class RegisterView(APIView):
    """Client self-registration for a given firm (tenant slug)."""

    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = [LoginRateThrottle]

    @extend_schema(request=RegisterSerializer, responses={201: dict})
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        with transaction.atomic():
            user = User.objects.create_user(
                email=d["email"],
                password=d["password"],
                full_name=d["full_name"],
                phone=d.get("phone", ""),
                tenant=d["tenant"],
                role_id=roles.CLIENT,
            )
            _link_client_profile(user)
            log_event(request, "auth.registered", user, actor=user, tenant=user.tenant)
        return Response(_token_payload(user), status=status.HTTP_201_CREATED)


def _link_client_profile(user):
    """Create/link the clients.Client record for a portal user (no-op until the clients app is installed)."""
    from django.apps import apps

    if not apps.is_installed("clients"):
        return
    Client = apps.get_model("clients", "Client")
    client = Client.objects.filter(tenant=user.tenant, email__iexact=user.email, portal_user__isnull=True).first()
    if client:
        client.portal_user = user
        client.save(update_fields=["portal_user", "updated_at"])
    else:
        Client.objects.create(
            tenant=user.tenant,
            client_type="individual",
            full_name=user.full_name,
            email=user.email,
            phone=user.phone,
            portal_user=user,
        )


class InvitationViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    """firm_admin invites employees or clients into their own firm."""

    serializer_class = InvitationSerializer
    permission_classes = [IsFirmAdmin]

    def get_queryset(self):
        qs = Invitation.objects.select_related("role", "tenant")
        if getattr(self, "swagger_fake_view", False):
            return qs.none()
        if self.request.user.role_id == roles.PLATFORM_ADMIN:
            return qs
        return qs.filter(tenant_id=self.request.user.tenant_id)

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx["tenant"] = self.request.user.tenant
        return ctx

    def create(self, request, *args, **kwargs):
        if not request.user.tenant_id:
            return error_response(
                "no_tenant",
                "Only firm administrators of a tenant can invite users.",
                http_status=status.HTTP_403_FORBIDDEN,
            )
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        inv = serializer.save(tenant=self.request.user.tenant, invited_by=self.request.user)
        link = f"{settings.FRONTEND_URL}/accept-invite?token={inv.token}"
        send_branded_email(
            inv.email,
            f"You are invited to {inv.tenant.name}",
            f"Join {inv.tenant.name} on OmniNotary",
            [
                f"{self.request.user.full_name} invited you to join {inv.tenant.name} as {inv.role.name}.",
                "Click the button below to set your name and password.",
            ],
            action_url=link,
            action_label="Accept invitation",
            details={
                "Firm": inv.tenant.name,
                "Role": inv.role.name,
                "Link expires": f"{inv.expires_at:%Y-%m-%d %H:%M %Z}",
            },
        )
        log_event(self.request, "invitation.created", inv, metadata={"email": inv.email, "role": inv.role_id})


class AcceptInviteView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = [LoginRateThrottle]

    @extend_schema(request=AcceptInviteSerializer, responses={201: dict})
    def post(self, request):
        serializer = AcceptInviteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        inv = d["invitation"]
        with transaction.atomic():
            user = User.objects.create_user(
                email=inv.email,
                password=d["password"],
                full_name=d["full_name"],
                phone=d.get("phone", ""),
                tenant=inv.tenant,
                office=inv.office,
                role_id=inv.role_id,
            )
            inv.accepted_at = timezone.now()
            inv.save(update_fields=["accepted_at", "updated_at"])
            if user.role_id == roles.CLIENT:
                _link_client_profile(user)
            log_event(request, "invitation.accepted", inv, actor=user, metadata={"user_id": user.pk})
        return Response(_token_payload(user), status=status.HTTP_201_CREATED)


class PasswordResetRequestView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = [LoginRateThrottle]

    @extend_schema(request=PasswordResetRequestSerializer, responses={200: dict})
    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = User.objects.filter(email__iexact=serializer.validated_data["email"], is_active=True).first()
        if user:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            link = f"{settings.FRONTEND_URL}/reset-password?uid={uid}&token={token}"
            send_branded_email(
                user.email,
                "Password reset",
                "Reset your password",
                [
                    f"Hello {user.full_name},",
                    "We received a request to reset your OmniNotary password. "
                    "If it was not you, ignore this email — your password stays unchanged.",
                ],
                action_url=link,
                action_label="Choose a new password",
            )
            log_event(request, "auth.password_reset_requested", user, actor=user)
        # Same response whether or not the account exists (no user enumeration).
        return Response({"detail": "If the account exists, a reset link has been sent."})


class PasswordResetConfirmView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = [LoginRateThrottle]

    @extend_schema(request=PasswordResetConfirmSerializer, responses={200: dict})
    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        user.set_password(serializer.validated_data["new_password"])
        user.save(update_fields=["password", "updated_at"])
        log_event(request, "auth.password_reset_completed", user, actor=user)
        return Response({"detail": "Password has been reset."})

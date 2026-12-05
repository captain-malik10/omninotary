import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from core import roles
from core.models import TenantOwnedModel, TimeStampedModel


class Role(TimeStampedModel):
    """Global reference table of the six platform roles (PK = code). See DECISIONS D3."""

    code = models.CharField(max_length=32, primary_key=True)
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return self.name


class Tenant(TimeStampedModel):
    class Plan(models.TextChoices):
        FREE = "free", "Free"
        STANDARD = "standard", "Standard"
        PROFESSIONAL = "professional", "Professional"
        ENTERPRISE = "enterprise", "Enterprise"

    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=80, unique=True)
    plan = models.CharField(max_length=20, choices=Plan.choices, default=Plan.STANDARD)
    is_active = models.BooleanField(default=True)
    jurisdiction_settings = models.JSONField(
        default=dict,
        blank=True,
        help_text="Jurisdiction-dependent rules: e.g. {'country': 'SO', 'remote_notarization_allowed': false, "
        "'esignature_legally_recognised': false, 'journal_retention_years': 10, "
        "'identity_check_validity_days': 365, 'currency': 'USD', 'default_tax_rate': 0}",
    )

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Office(TenantOwnedModel):
    tenant = models.ForeignKey(Tenant, on_delete=models.PROTECT, related_name="offices")
    name = models.CharField(max_length=200)
    address = models.TextField(blank=True)
    timezone = models.CharField(max_length=64, default="Africa/Mogadishu")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["tenant", "name"], name="uniq_office_name_per_tenant")]

    def __str__(self):
        return f"{self.name} ({self.tenant})"


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, password, **extra):
        if not email:
            raise ValueError("Email is required.")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        extra.setdefault("role_id", roles.CLIENT)
        return self._create_user(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        extra.setdefault("role_id", roles.PLATFORM_ADMIN)
        extra.setdefault("full_name", "Platform Administrator")
        return self._create_user(email, password, **extra)

    def get_by_natural_key(self, email):
        return self.get(email__iexact=email)


class User(AbstractBaseUser, PermissionsMixin, TimeStampedModel):
    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=200)
    role = models.ForeignKey(Role, on_delete=models.PROTECT, related_name="users", default=roles.CLIENT)
    tenant = models.ForeignKey(
        Tenant,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="users",
        help_text="NULL only for platform administrators (DECISIONS D8).",
    )
    office = models.ForeignKey(Office, on_delete=models.SET_NULL, null=True, blank=True, related_name="staff")
    phone = models.CharField(max_length=32, blank=True)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False, help_text="Django admin site access only.")

    objects = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        ordering = ["email"]
        indexes = [models.Index(fields=["tenant", "role"])]

    def __str__(self):
        return self.email

    def clean(self):
        super().clean()
        if self.role_id != roles.PLATFORM_ADMIN and not self.tenant_id:
            raise ValidationError({"tenant": "Non-platform users must belong to a tenant."})
        if self.office_id and self.office.tenant_id != self.tenant_id:
            raise ValidationError({"office": "Office must belong to the user's tenant."})

    @property
    def is_platform_admin(self):
        return self.role_id == roles.PLATFORM_ADMIN

    @property
    def is_firm_staff(self):
        return self.role_id in roles.STAFF_ROLES

    @property
    def is_client(self):
        return self.role_id == roles.CLIENT


def _invitation_token():
    return secrets.token_urlsafe(32)


def _invitation_expiry():
    return timezone.now() + timedelta(days=getattr(settings, "INVITATION_TTL_DAYS", 7))


class Invitation(TenantOwnedModel):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="invitations")
    email = models.EmailField()
    role = models.ForeignKey(Role, on_delete=models.PROTECT, related_name="invitations")
    office = models.ForeignKey(Office, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    token = models.CharField(max_length=64, unique=True, default=_invitation_token, editable=False)
    expires_at = models.DateTimeField(default=_invitation_expiry)
    accepted_at = models.DateTimeField(null=True, blank=True)
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Invitation {self.email} → {self.tenant} ({self.role_id})"

    @property
    def is_expired(self):
        return timezone.now() >= self.expires_at

    @property
    def is_usable(self):
        return self.accepted_at is None and not self.is_expired

"""Django settings for OmniNotary & Legal Services (config driven by django-environ)."""

from datetime import timedelta
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(
    DEBUG=(bool, False),
    ALLOWED_HOSTS=(list, ["localhost", "127.0.0.1"]),
    CORS_ALLOWED_ORIGINS=(list, []),
    CSRF_TRUSTED_ORIGINS=(list, []),
)
environ.Env.read_env(env.str("ENV_FILE", default=str(BASE_DIR / ".env")))

SECRET_KEY = env("SECRET_KEY", default="dev-insecure-change-me")
DEBUG = env("DEBUG")
ALLOWED_HOSTS = env("ALLOWED_HOSTS")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    # third party
    "rest_framework",
    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    "django_filters",
    "drf_spectacular",
    "drf_spectacular_sidecar",
    # local
    "core",
    "accounts",
    "audit",
    "clients",
    "scheduling",
    "notary",
    "matters",
    "documents",
    "billing",
    "comms",
]

MIDDLEWARE = [
    "core.middleware.ForwardedHostMiddleware",  # sanitises X-Forwarded-Host before anything calls get_host() (D79)
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",  # /static (admin, Swagger) and, if SPA_DIST is set, the React build
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

if env("DATABASE_URL", default=""):
    # Hosted database (Render + Supabase, D79): one connection string, e.g. the Supabase *Session pooler* URL
    # postgresql://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres
    # TLS is required unless the URL itself says otherwise (?sslmode=...). Session mode keeps one server connection per
    # client connection, so persistent connections (CONN_MAX_AGE) are safe; health checks drop ones the pooler closed.
    _db = env.db_url("DATABASE_URL", engine="django.db.backends.postgresql")
    _db.setdefault("OPTIONS", {})
    _db["OPTIONS"].setdefault("sslmode", env("DB_SSLMODE", default="require"))
    _db["OPTIONS"].setdefault("connect_timeout", env.int("DB_CONNECT_TIMEOUT", default=10))
    _db["CONN_MAX_AGE"] = env.int("DB_CONN_MAX_AGE", default=60)
    _db["CONN_HEALTH_CHECKS"] = True
    DATABASES = {"default": _db}
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": env("DB_NAME", default="omninotary"),
            "USER": env("DB_USER", default="omninotary"),
            "PASSWORD": env("DB_PASSWORD", default=""),
            "HOST": env("DB_HOST", default="localhost"),
            "PORT": env("DB_PORT", default="5432"),
            "CONN_MAX_AGE": env.int("DB_CONN_MAX_AGE", default=60),
            "OPTIONS": {"connect_timeout": env.int("DB_CONNECT_TIMEOUT", default=5)},
        }
    }

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = env("TIME_ZONE", default="Africa/Mogadishu")
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# Optional single-origin mode (Windows demo behind a Cloudflare tunnel, D78): Django also serves the built SPA.
# Empty (default) = off; Nginx serves the SPA in the Ubuntu deployment.
SPA_DIST = env("SPA_DIST", default="")
if SPA_DIST and (Path(SPA_DIST) / "index.html").is_file():
    WHITENOISE_ROOT = SPA_DIST
    WHITENOISE_INDEX_FILE = True
MEDIA_URL = "media/"
MEDIA_ROOT = Path(env("MEDIA_ROOT", default=str(BASE_DIR / "media")))
# Where uploaded/generated document files live: "filesystem" (MEDIA_ROOT, default) or "database" (PostgreSQL via
# core.storage.DatabaseStorage) for hosts without a persistent disk, e.g. Render free (D79).
FILE_STORAGE = env("FILE_STORAGE", default="filesystem")
STORAGES = {
    "default": {
        "BACKEND": "core.storage.DatabaseStorage"
        if FILE_STORAGE == "database"
        else "django.core.files.storage.FileSystemStorage"
    },
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Upload limits (PDF Â§7)
UPLOAD_MAX_BYTES = env.int("UPLOAD_MAX_BYTES", default=10 * 1024 * 1024)
UPLOAD_ALLOWED_MIME_TYPES = env.list(
    "UPLOAD_ALLOWED_MIME_TYPES",
    default=[
        "application/pdf",
        "image/png",
        "image/jpeg",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ],
)
SIGNED_URL_MAX_AGE = env.int("SIGNED_URL_MAX_AGE", default=300)  # 5 minutes
DATA_UPLOAD_MAX_MEMORY_SIZE = UPLOAD_MAX_BYTES + 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 2_621_440

# --- DRF ---
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework_simplejwt.authentication.JWTAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_PAGINATION_CLASS": "core.pagination.StandardPagination",
    "PAGE_SIZE": 25,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "core.exceptions.custom_exception_handler",
    "DEFAULT_THROTTLE_CLASSES": [
        "core.throttles.ProxyAwareAnonRateThrottle",
        "core.throttles.ProxyAwareUserRateThrottle",
    ],
    # One reverse proxy (Nginx) in front of Gunicorn; the throttles use core.net.client_ip (D74).
    "NUM_PROXIES": 1,
    "DEFAULT_THROTTLE_RATES": {
        "anon": env("THROTTLE_ANON", default="60/min"),
        "user": env("THROTTLE_USER", default="600/min"),
        "login": env("THROTTLE_LOGIN", default="10/min"),
    },
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=env.int("JWT_ACCESS_MINUTES", default=30)),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=env.int("JWT_REFRESH_DAYS", default=7)),
    # Rotation ON (D69): the SPA keeps the access token across reloads and refreshes single-flight, so an interrupted
    # refresh no longer logs users out. A rotated refresh token is blacklisted and cannot be reused.
    "ROTATE_REFRESH_TOKENS": env.bool("JWT_ROTATE_REFRESH", default=True),
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
}

SPECTACULAR_SETTINGS = {
    "TITLE": "OmniNotary & Legal Services API",
    "DESCRIPTION": "Multi-tenant notary and legal services platform (assessment build â€” demo integrations, "
    "no legal validity claimed).",
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "SCHEMA_PATH_PREFIX": r"/api",
    "ENUM_NAME_OVERRIDES": {
        "ServiceCategoryEnum": "scheduling.models.Service.Category",
        "DocumentCategoryEnum": "documents.models.Document.Category",
        "TemplateCategoryEnum": "documents.models.Template.Category",
        "MatterCategoryEnum": "matters.models.LegalMatter.Category",
        "IdentityCheckMethodEnum": "clients.models.IdentityCheck.Method",
        "PaymentMethodEnum": "billing.models.Payment.Method",
        "AppointmentModeEnum": "scheduling.models.Appointment.Mode",
        "NotarialActModeEnum": [("in_person", "In person"), ("remote_demo", "Remote (demo)")],
        "AppointmentStatusEnum": "scheduling.models.Appointment.Status",
        "IdentityCheckStatusEnum": "clients.models.IdentityCheck.Status",
        "ClientIdentificationStatusEnum": "clients.models.Client.IdentificationStatus",
        "NotarialActStatusEnum": "notary.models.NotarialAct.Status",
        "MatterStatusEnum": "matters.models.LegalMatter.Status",
        "TaskStatusEnum": "matters.models.MatterTask.Status",
        "DeadlineStatusEnum": "matters.models.Deadline.Status",
        "ApprovalStatusEnum": "matters.models.Approval.Status",
        "ConflictCheckStatusEnum": "matters.models.ConflictCheck.Status",
        "TemplateStatusEnum": "documents.models.Template.Status",
        "DocumentRequestStatusEnum": "documents.models.DocumentRequest.Status",
        "InvoiceStatusEnum": "billing.models.Invoice.Status",
        "PaymentStatusEnum": "billing.models.Payment.Status",
    },
    "TAGS": [
        {"name": "auth", "description": "Login (JWT), refresh, logout, registration, invitations, password reset."},
        {"name": "clients", "description": "Client intake & profiles (PDF Â§6 GET/POST /api/clients)."},
        {"name": "identity-checks", "description": "Identity verification workflow and review."},
        {
            "name": "appointments",
            "description": "Booking, transitions (confirm/reschedule/cancel/reject/return), slots.",
        },
        {"name": "notarial-acts", "description": "Notarial acts and completion guard."},
        {"name": "journal-entries", "description": "Append-only notary journal."},
        {"name": "matters", "description": "Legal matters, conflict checks, tasks."},
        {"name": "documents", "description": "Upload, versions, signed downloads."},
        {"name": "invoices", "description": "Invoices, test-mode payments, refunds."},
        {"name": "reports", "description": "Dashboard overview and CSV export."},
    ],
    # Self-hosted Swagger/Redoc assets (Nginx CSP blocks CDNs)
    "SWAGGER_UI_DIST": "SIDECAR",
    "SWAGGER_UI_FAVICON_HREF": "SIDECAR",
    "REDOC_DIST": "SIDECAR",
}

# --- CORS / CSRF ---
CORS_ALLOWED_ORIGINS = env("CORS_ALLOWED_ORIGINS")
CSRF_TRUSTED_ORIGINS = env("CSRF_TRUSTED_ORIGINS")
# Proxies allowed to set X-Forwarded-For: single IPs or CIDR ranges (Nginx on the same host by default; Render +
# Cloudflare ranges in render.yaml). See core/net.py.
TRUSTED_PROXIES = env.list("TRUSTED_PROXIES", default=["127.0.0.1", "::1"])
# Behind the Cloudflare Worker (D79) the browser's host is *.workers.dev while Render sees *.onrender.com: honour the
# Worker's X-Forwarded-Host so absolute URLs (signed downloads, redirects) point at the public origin. Still checked
# against ALLOWED_HOSTS. Off by default (Nginx passes the real Host).
USE_X_FORWARDED_HOST = env.bool("USE_X_FORWARDED_HOST", default=False)

# --- Email ---
# Console backend by default (emails printed to the server log). For real delivery set EMAIL_BACKEND to
# django.core.mail.backends.smtp.EmailBackend and the SMTP_* values below in .env (never commit credentials).
EMAIL_BACKEND = env("EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = env("EMAIL_HOST", default="localhost")
EMAIL_PORT = env.int("EMAIL_PORT", default=587)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=True)
EMAIL_USE_SSL = env.bool("EMAIL_USE_SSL", default=False)
EMAIL_TIMEOUT = env.int("EMAIL_TIMEOUT", default=15)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="OmniNotary <no-reply@omninotary.example.com>")
FRONTEND_URL = env("FRONTEND_URL", default="http://localhost:5173")
INVITATION_TTL_DAYS = env.int("INVITATION_TTL_DAYS", default=7)
# Demo data: `manage.py reset_demo` only runs when this is True (DECISIONS D54).
ALLOW_DEMO_RESET = env.bool("ALLOW_DEMO_RESET", default=False)

# --- Security (production) ---
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
if not DEBUG:
    SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=True)
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=31536000)
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = "DENY"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", default="INFO")},
}

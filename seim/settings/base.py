"""
Base settings for SEIM project.

This file contains settings that are common to all environments.
Environment-specific settings should be in separate files.
"""

import os
from pathlib import Path

import environ

from core.branding import DEFAULT_INSTITUTION, merge_institution_config
from core.static_headers import whitenoise_add_headers

from .secret_files import load_secret_file_env

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# Initialise environment variables
env = environ.Env()
environ.Env.read_env(os.path.join(BASE_DIR, ".env"))
# Docker Compose secrets expose paths via *_FILE; hydrate before env("SECRET_KEY").
load_secret_file_env()

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = env("SECRET_KEY")

# Reported by /health/ and as the Sentry release; set SENTRY_RELEASE to the deployed git SHA or tag.
VERSION = (
    env("SENTRY_RELEASE", default="") or env("GIT_COMMIT", default="")[:40] or "1.0.0"
)
DJANGO_ENV = env("DJANGO_ENV", default="development").split("#")[0].strip()
LOG_FORMAT = env("LOG_FORMAT", default="json")
LOG_LEVEL = env("LOG_LEVEL", default="INFO")
SENTRY_DSN = env("SENTRY_DSN", default="")
SENTRY_ENVIRONMENT = env("SENTRY_ENVIRONMENT", default=DJANGO_ENV)
SENTRY_TRACES_SAMPLE_RATE = env.float("SENTRY_TRACES_SAMPLE_RATE", default=0.05)
SENTRY_SAMPLE_RATE = env.float("SENTRY_SAMPLE_RATE", default=1.0)
# Minimum level sent to GlitchTip as structured logs (``off`` disables log capture).
SENTRY_LOGS_LEVEL = env("SENTRY_LOGS_LEVEL", default="WARNING")
# Outgoing requests that may carry trace headers: our own site only.
# Empty = FRONTEND_BASE_URL only (see init_sentry call in production/development settings).
SENTRY_TRACE_PROPAGATION_TARGETS = env.list(
    "SENTRY_TRACE_PROPAGATION_TARGETS", default=[]
)
# Git commit of the running build (set by the deploy script; empty when unknown).
BUILD_COMMIT = env("GIT_COMMIT", default="").strip()[:40]

# Tester toolkit (qa app). Tools are active only when TESTER_TOOLS_ENABLED is true
# AND DEPLOY_TIER is "development" or "test" AND the user has User.is_tester.
# production.py defaults DEPLOY_TIER to "production" so real prod fails closed.
TESTER_TOOLS_ENABLED = env.bool("TESTER_TOOLS_ENABLED", default=False)
DEPLOY_TIER = env("DEPLOY_TIER", default="development").strip().lower()
# Shared password for seeded demo accounts (seed_test_accounts). Never committed.
TESTER_DEMO_PASSWORD = env("TESTER_DEMO_PASSWORD", default="")
QA_MAX_ATTACHMENTS = env.int("QA_MAX_ATTACHMENTS", default=5)
QA_MAX_IMAGE_MB = env.int("QA_MAX_IMAGE_MB", default=10)
QA_MAX_VIDEO_MB = env.int("QA_MAX_VIDEO_MB", default=25)

# Used by django.core.mail.send_mail and Celery notification tasks (From: header).
# SMTP/SES settings files may override this when those backends are selected.
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="noreply@seim.local")

# Outgoing email quota / rate limiting (used when EMAIL_BACKEND is RateLimitedEmailBackend).
# Defaults stay safely under a 100/day + 3000/month + 2 req/s free-tier provider.
EMAIL_DELIVERY_BACKEND = env(
    "EMAIL_DELIVERY_BACKEND",
    default="django.core.mail.backends.smtp.EmailBackend",
)
EMAIL_DAILY_LIMIT = env.int("EMAIL_DAILY_LIMIT", default=90)
EMAIL_PRIORITY_RESERVE = env.int("EMAIL_PRIORITY_RESERVE", default=15)
EMAIL_MONTHLY_LIMIT = env.int("EMAIL_MONTHLY_LIMIT", default=2850)
EMAIL_MIN_INTERVAL_SECONDS = env.float("EMAIL_MIN_INTERVAL_SECONDS", default=0.6)
EMAIL_QUOTA_RESET_TIMEZONE = env("EMAIL_QUOTA_RESET_TIMEZONE", default="UTC")
EMAIL_DEFERRED_MAX_RETRIES = env.int("EMAIL_DEFERRED_MAX_RETRIES", default=5)

# Fallback origin for SPA links in emails (no trailing slash). Paths use /seim/...
# HTTP views prefer the current request origin so tunnel/Tailscale hosts work.
FRONTEND_BASE_URL = env("FRONTEND_BASE_URL", default="http://localhost:8001").rstrip(
    "/"
)

# Google Calendar OAuth (optional). When unset, connect/sync APIs return 503.
GOOGLE_OAUTH_CLIENT_ID = env("GOOGLE_OAUTH_CLIENT_ID", default="")
GOOGLE_OAUTH_CLIENT_SECRET = env("GOOGLE_OAUTH_CLIENT_SECRET", default="")
GOOGLE_OAUTH_REDIRECT_URI = env("GOOGLE_OAUTH_REDIRECT_URI", default="")

# Application definition
DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]

THIRD_PARTY_APPS = [
    # Wagtail CMS
    "wagtail.contrib.forms",
    "wagtail.contrib.redirects",
    "wagtail.embeds",
    "wagtail.sites",
    "wagtail.users",
    "wagtail.snippets",
    "wagtail.documents",
    "wagtail.images",
    "wagtail.search",
    "wagtail.admin",
    "wagtail",
    "wagtail.contrib.settings",
    "wagtail.contrib.table_block",
    "wagtail.contrib.routable_page",
    "wagtail.api.v2",
    "wagtailseo",
    "wagtailmarkdown",
    "modelcluster",
    "taggit",
    # DRF and API
    "rest_framework",
    "corsheaders",
    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
    "drf_spectacular",
    "django_js_reverse",
    "channels",
]

LOCAL_APPS = [
    "cms",  # Wagtail CMS pages and content
    "exchange",
    "notifications",
    "documents",
    "accounts",
    "core",
    "analytics",
    "api",
    "grades",
    "application_forms",  # Custom form types and submissions (separate from dynforms package)
    "workflows",
    "data_management",
    "toefl",
    "qa",  # Tester toolkit: issue reports, demo accounts, outbox (env-gated)
]

INSTALLED_APPS = (
    DJANGO_APPS
    + THIRD_PARTY_APPS
    + LOCAL_APPS
    + [
        "crispy_forms",
        "crispy_bootstrap5",
        "crisp_modals",
        "itemlist",
        "dynforms",
        "django_celery_beat",
    ]
)

MIDDLEWARE = [
    "core.observability.RequestIdMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",  # For i18n language detection
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "core.middleware.PrefetchUserRolesMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # Wagtail Middleware
    "wagtail.contrib.redirects.middleware.RedirectMiddleware",
    # API Response Caching Middleware
    "core.cache.APICacheMiddleware",
]

ROOT_URLCONF = "seim.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [
            BASE_DIR / "templates",  # Keep for Django admin/Wagtail
            BASE_DIR / "frontend-vue" / "dist",  # Vue.js SPA build output
        ],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "django.template.context_processors.static",
                "wagtail.contrib.settings.context_processors.settings",
                "core.context_processors.institution",
                "cms.context_processors.uadec_cms_assets",
            ],
        },
    },
]

WSGI_APPLICATION = "seim.wsgi.application"
ASGI_APPLICATION = "seim.asgi.application"

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

# Internationalization
LANGUAGE_CODE = "en-us"

# Internationalization
# https://docs.djangoproject.com/en/5.2/topics/i18n/
USE_I18N = True
USE_L10N = True
USE_TZ = True
TIME_ZONE = "UTC"

# Supported languages
LANGUAGES = [
    ("en", "English"),
    ("es", "Español"),
    ("fr", "Français"),
    ("de", "Deutsch"),
]

# Locale paths
LOCALE_PATHS = [
    BASE_DIR / "locale",
]

# Static files (CSS, JavaScript, Images)
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
_branding_dir = BASE_DIR / "branding"
if _branding_dir.is_dir():
    STATICFILES_DIRS.append(_branding_dir)

# If the Vue SPA has been built, include its compiled assets so `collectstatic`
# can serve them via WhiteNoise in production(-like) containers.
_vue_dist_dir = BASE_DIR / "frontend-vue" / "dist"
if _vue_dist_dir.is_dir():
    # Include dist (not dist/assets) so collected files keep the `assets/` path
    # Vite emits in production HTML.
    STATICFILES_DIRS.append(_vue_dist_dir)

STATICFILES_FINDERS = [
    "django.contrib.staticfiles.finders.FileSystemFinder",
    "django.contrib.staticfiles.finders.AppDirectoriesFinder",
]

# WhiteNoise configuration for production
STATICFILES_STORAGE = "whitenoise.storage.CompressedManifestStaticFilesStorage"
# Default non-hashed max-age is 60s; HTML entry docs (SPA index.html under /static/)
# must not be cached at all — hashed assets keep immutable forever via Manifest storage.
WHITENOISE_ADD_HEADERS_FUNCTION = whitenoise_add_headers

# Default primary key field type
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
FORMS_URLFIELD_ASSUME_HTTPS = True

# Custom user model
AUTH_USER_MODEL = "accounts.User"

# Authentication settings
LOGIN_URL = "/seim/login/"
LOGIN_REDIRECT_URL = "/seim/dashboard/"
LOGOUT_REDIRECT_URL = "/seim/login/"

# REST Framework Configuration
REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "core.exceptions.seim_exception_handler",
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_PAGINATION_CLASS": "core.pagination.StandardResultsSetPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "100/hour",  # Anonymous users: 100 requests per hour
        "user": "1000/hour",  # Authenticated users: 1000 requests per hour
        "burst": "10/minute",  # Burst rate for login/register endpoints
        # IP safety net for resend-verification; per-email 1/5min is in accounts.resend_verification
        "resend_verification": "10/hour",
        # Tester toolkit (qa app); applied on the views themselves.
        "qa_issue": "20/hour",
        "qa_upload": "60/hour",
        "qa_demo_login": "30/hour",
        "qa_reset": "1/minute",
    },
}

# JWT Settings
from datetime import timedelta

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=60),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=1),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "ALGORITHM": "HS256",
    "SIGNING_KEY": SECRET_KEY,
    "VERIFYING_KEY": None,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "AUTH_HEADER_NAME": "HTTP_AUTHORIZATION",
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
    "AUTH_TOKEN_CLASSES": ("rest_framework_simplejwt.tokens.AccessToken",),
    "TOKEN_TYPE_CLAIM": "token_type",
    # Token-family reuse detection (see accounts.token_family).
    "TOKEN_OBTAIN_SERIALIZER": "accounts.jwt_views.CustomTokenObtainPairSerializer",
    "TOKEN_REFRESH_SERIALIZER": "accounts.token_family.FamilyTokenRefreshSerializer",
}

# DRF Spectacular Settings for API Documentation
SPECTACULAR_SETTINGS = {
    "TITLE": "SEIM API",
    "DESCRIPTION": """
    Student Exchange Information Manager (SEIM) API

    A comprehensive API for managing student exchange programs, applications, documents, and notifications.

    ## Features
    - **User Management**: Registration, authentication, and role-based access control
    - **Program Management**: Create and manage exchange programs with eligibility criteria
    - **Application Workflow**: Complete application lifecycle from draft to completion
    - **Document Management**: File upload, validation, and resubmission workflows
    - **Notifications**: Email and in-app notification system
    - **Analytics**: Reporting and dashboard metrics

    ## Authentication
    This API uses JWT (JSON Web Token) authentication. Include the token in the Authorization header:
    ```
    Authorization: Bearer <your_token>
    ```

    ## Roles
    - **Student**: Can create applications, upload documents, view their own data
    - **Coordinator**: Can review applications, validate documents, manage programs
    - **Admin**: Full system access, user management, analytics
    """,
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "SCHEMA_PATH_PREFIX": "/api/",
    "CONTACT": {
        "name": "SEIM Development Team",
        "email": "support@seim.local",
    },
    "LICENSE": {
        "name": "MIT License",
        "url": "https://opensource.org/licenses/MIT",
    },
    "TAGS": [
        {
            "name": "authentication",
            "description": "User authentication and authorization endpoints",
        },
        {
            "name": "accounts",
            "description": "User account management and profile operations",
        },
        {
            "name": "programs",
            "description": "Exchange program management and configuration",
        },
        {
            "name": "applications",
            "description": "Student application workflow and management",
        },
        {
            "name": "documents",
            "description": "Document upload, validation, and management",
        },
        {
            "name": "notifications",
            "description": "Email and in-app notification system",
        },
        {"name": "analytics", "description": "Reporting, metrics, and dashboard data"},
    ],
    "EXTERNAL_DOCS": {
        "description": "SEIM Documentation",
        "url": "http://localhost:8000/docs/",
    },
    "SERVERS": [
        {
            "url": "/",
            "description": "This host (Try it out uses the same origin as the docs page)",
        },
        {
            "url": "http://localhost:8001",
            "description": "Local Docker Compose (default web port)",
        },
        {"url": "http://localhost:8000", "description": "Alternate local port"},
        {"url": "https://api.seim.local", "description": "Production server"},
    ],
    "SECURITY": [{"jwtAuth": []}],
    "SECURITY_DEFINITIONS": {
        "jwtAuth": {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
        }
    },
}

# CORS Configuration (environment-specific - see development.py and production.py)
CORS_ALLOW_CREDENTIALS = True

# Celery Configuration — JSON only (no pickle). Drain any in-flight pickled
# tasks before deploying a worker that rejects non-JSON content.
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = "UTC"
# Retry broker connect on worker/beat startup (Compose/stack restarts; Celery 6+).
# Backoff is built-in; max_retries bounds wait (~tens of seconds with default timeout).
CELERY_BROKER_CONNECTION_RETRY = True
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_BROKER_CONNECTION_MAX_RETRIES = env.int(
    "CELERY_BROKER_CONNECTION_MAX_RETRIES", default=30
)
CELERY_BROKER_CONNECTION_TIMEOUT = env.float(
    "CELERY_BROKER_CONNECTION_TIMEOUT", default=5.0
)
CELERY_BROKER_TRANSPORT_OPTIONS = {
    "socket_connect_timeout": env.int(
        "CELERY_BROKER_SOCKET_CONNECT_TIMEOUT", default=5
    ),
    "socket_timeout": env.int("CELERY_BROKER_SOCKET_TIMEOUT", default=5),
    "retry_on_timeout": True,
}

# Security Settings
SECURE_BROWSER_XSS_FILTER = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"

# Redis Cache Configuration — JSON serializer (no pickle). Values must be
# JSON-serializable; full-page HttpResponse caching is not supported.
CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": "redis://redis:6379/1",
        "OPTIONS": {
            "CLIENT_CLASS": "django_redis.client.DefaultClient",
            "SERIALIZER": "django_redis.serializers.json.JSONSerializer",
        },
        "TIMEOUT": 300,  # Default: 5 minutes
    }
}

CRISPY_ALLOWED_TEMPLATE_PACKS = "bootstrap5"
CRISPY_TEMPLATE_PACK = "bootstrap5"

# Virus Scanner Configuration
# Development/test default to mock. Production settings re-resolve via
# seim.settings.virus_scanner.resolve_virus_scanner_type (fail closed).
VIRUS_SCANNER_TYPE = env(
    "VIRUS_SCANNER_TYPE", default="mock"
)  # Options: 'clamav', 'clamav_cli', 'mock'
VIRUS_SCANNER_ALLOW_MOCK = env.bool("VIRUS_SCANNER_ALLOW_MOCK", default=False)
VIRUS_SCANNER_CONFIG = {
    "socket_path": env("VIRUS_SCANNER_SOCKET_PATH", default=None),
    "host": env("VIRUS_SCANNER_HOST", default="localhost"),
    "port": env.int("VIRUS_SCANNER_PORT", default=3310),
    "timeout": env.int("VIRUS_SCANNER_TIMEOUT", default=30),
    "clamscan_path": env("VIRUS_SCANNER_CLAMSCAN_PATH", default="clamscan"),
    "simulate_infected": env.bool("VIRUS_SCANNER_SIMULATE_INFECTED", default=False),
    "threat_name": env("VIRUS_SCANNER_THREAT_NAME", default="TestVirus"),
}
VIRUS_SCAN_FAIL_SECURE = env.bool("VIRUS_SCAN_FAIL_SECURE", default=True)

# Channels Configuration
CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        "CONFIG": {
            "hosts": [env("REDIS_URL", default="redis://redis:6379/2")],
        },
    },
}

# WebSocket Configuration
WEBSOCKET_ENABLED = env.bool("WEBSOCKET_ENABLED", default=True)
WEBSOCKET_RECONNECT_INTERVAL = env.int("WEBSOCKET_RECONNECT_INTERVAL", default=5000)
# Deprecated emergency opt-in: allow JWT in ?token= (leaks into proxy/CDN logs).
# Default off — use Sec-WebSocket-Protocol (seim.jwt + access token) instead.
WEBSOCKET_ALLOW_QUERY_JWT = env.bool("WEBSOCKET_ALLOW_QUERY_JWT", default=False)

# Feature Flags
FEATURE_FLAGS = {
    "WEBSOCKET_NOTIFICATIONS": env.bool(
        "FEATURE_WEBSOCKET_NOTIFICATIONS", default=True
    ),
    "ADVANCED_SEARCH": env.bool("FEATURE_ADVANCED_SEARCH", default=True),
    "CALENDAR_VIEW": env.bool("FEATURE_CALENDAR_VIEW", default=True),
    "NOTIFICATION_CENTER": env.bool("FEATURE_NOTIFICATION_CENTER", default=True),
}

# Exchange agreement expiry: notify staff when end_date is exactly N days away (comma-separated).
_AGREEMENT_EXP_DAYS = env.str("AGREEMENT_EXPIRATION_REMINDER_DAYS", default="90,30,7")
AGREEMENT_EXPIRATION_REMINDER_DAYS = [
    int(x.strip()) for x in _AGREEMENT_EXP_DAYS.split(",") if x.strip().isdigit()
] or [90, 30, 7]

_AGREEMENT_EXP_STATUSES = env.str(
    "AGREEMENT_EXPIRATION_REMINDER_STATUSES",
    default="active,renewal_pending",
)
AGREEMENT_EXPIRATION_REMINDER_STATUSES = [
    s.strip() for s in _AGREEMENT_EXP_STATUSES.split(",") if s.strip()
] or ["active", "renewal_pending"]

# Institution branding (UAdeC is the default/example production theme).
# Precedence: env vars > tenant_config.json > branding/institution.json
# > branding/<slug>/config.json > defaults. See docs/white_labeling.md.
TENANT_CONFIG_FILE = env(
    "TENANT_CONFIG_FILE",
    default=str(BASE_DIR / "tenant_config.json"),
)
INSTITUTION_CONFIG_FILE = env(
    "INSTITUTION_CONFIG_FILE",
    default=str(BASE_DIR / "branding" / "institution.json"),
)
_INSTITUTION_FILE = merge_institution_config(
    BASE_DIR,
    override_path=INSTITUTION_CONFIG_FILE,
    tenant_path=TENANT_CONFIG_FILE,
)


def _institution_env(name: str, fallback: str = "") -> str:
    return env(
        name,
        default=_INSTITUTION_FILE.get(name, DEFAULT_INSTITUTION.get(name, fallback)),
    )


INSTITUTION_SLUG = _institution_env("INSTITUTION_SLUG", "uadec")
INSTITUTION_NAME = _institution_env("INSTITUTION_NAME")
INSTITUTION_SHORT_NAME = _institution_env("INSTITUTION_SHORT_NAME")
INSTITUTION_TAGLINE = _institution_env("INSTITUTION_TAGLINE")
INSTITUTION_DEPARTMENT = _institution_env("INSTITUTION_DEPARTMENT")
INSTITUTION_LOCATION = _institution_env("INSTITUTION_LOCATION")
INSTITUTION_WEBSITE = _institution_env("INSTITUTION_WEBSITE")
INSTITUTION_EMAIL = _institution_env("INSTITUTION_EMAIL")
INSTITUTION_PHONE = _institution_env("INSTITUTION_PHONE")
INSTITUTION_ADDRESS = _institution_env("INSTITUTION_ADDRESS")
INSTITUTION_LOGO_URL = _institution_env("INSTITUTION_LOGO_URL")
INSTITUTION_NAV_BRAND = _institution_env("INSTITUTION_NAV_BRAND")
INSTITUTION_SOCIAL_FACEBOOK = _institution_env("INSTITUTION_SOCIAL_FACEBOOK")
INSTITUTION_SOCIAL_TWITTER = _institution_env("INSTITUTION_SOCIAL_TWITTER")
INSTITUTION_SOCIAL_INSTAGRAM = _institution_env("INSTITUTION_SOCIAL_INSTAGRAM")
INSTITUTION_THEME_CSS = _institution_env("INSTITUTION_THEME_CSS", "uadec/theme.css")
INSTITUTION_THEME = {
    "primary": _institution_env("BRAND_PRIMARY", "#2E5790"),
    "primary_light": _institution_env("BRAND_PRIMARY_LIGHT", "#3251AC"),
    "primary_dark": _institution_env("BRAND_PRIMARY_DARK", "#1E3A5F"),
    "accent": _institution_env("BRAND_ACCENT", "#BF9B4C"),
    "accent_light": _institution_env("BRAND_ACCENT_LIGHT", "#EDB621"),
    "accent_dark": _institution_env("BRAND_ACCENT_DARK", "#A6863D"),
    "navy": _institution_env("BRAND_NAVY", "#1E3A5F"),
    "orange": _institution_env("BRAND_ORANGE", "#E67E22"),
    "text": _institution_env("BRAND_TEXT", "#2C3E50"),
}

# Wagtail CMS Configuration
WAGTAIL_SITE_NAME = env(
    "WAGTAIL_SITE_NAME",
    default=f"SEIM - {INSTITUTION_SHORT_NAME}",
)
WAGTAILADMIN_BASE_URL = env("WAGTAILADMIN_BASE_URL", default="http://localhost:8000")

# Wagtail API Configuration
WAGTAILAPI_BASE_URL = env("WAGTAILADMIN_BASE_URL", default="http://localhost:8000")
WAGTAILAPI_LIMIT_MAX = 100
WAGTAILAPI_SEARCH_ENABLED = True

# Media files configuration for Wagtail
MEDIA_ROOT = BASE_DIR / "media"
MEDIA_URL = "/media/"

# Public CMS/Wagtail image trees remain readable without auth.
# Everything else under MEDIA_URL is ACL-checked by ``core.media_views.serve_media``.
MEDIA_PUBLIC_PREFIXES = (
    "images/",
    "original_images/",
)
MEDIA_PROTECTED_PREFIXES = (
    "documents/",
    "agreement_repository/",
    "document_templates/",
    "qa_issues/",
)
# When nginx terminates media, Django returns X-Accel-Redirect to this internal URL.
MEDIA_INTERNAL_URL = "/internal_media/"
USE_X_ACCEL_REDIRECT = env.bool("USE_X_ACCEL_REDIRECT", default=False)

# Wagtail search backend
WAGTAILSEARCH_BACKENDS = {
    "default": {
        "BACKEND": "wagtail.search.backends.database",
    }
}

# Wagtail image formats
WAGTAILIMAGES_FORMAT_CONVERSIONS = {
    "webp": "webp",
    "jpeg": "jpeg",
}

# Wagtail custom image renditions
WAGTAILIMAGES_EXTENSIONS = ["gif", "jpg", "jpeg", "png", "webp", "svg"]

# Wagtail image max upload size (10MB)
WAGTAILIMAGES_MAX_UPLOAD_SIZE = 10 * 1024 * 1024

# Enable Wagtail image feature detection (faces, etc.)
WAGTAILIMAGES_FEATURE_DETECTION_ENABLED = False

# Wagtail document max upload size (50MB)
WAGTAILDOCS_MAX_UPLOAD_SIZE = 50 * 1024 * 1024

# Enable Wagtail workflows and moderation
WAGTAIL_WORKFLOW_ENABLED = True
WAGTAIL_MODERATION_ENABLED = True

# Wagtail email notification settings
WAGTAILADMIN_NOTIFICATION_FROM_EMAIL = env(
    "DEFAULT_FROM_EMAIL", default="noreply@seim.local"
)
WAGTAILADMIN_NOTIFICATION_USE_HTML = True

# Wagtail admin UI customization
WAGTAIL_ENABLE_UPDATE_CHECK = False  # Disable update check in production
WAGTAIL_GRAVATAR_PROVIDER_URL = None  # Disable Gravatar

# Wagtail user admin uses Django's AUTH_USER_MODEL (accounts.User) with the
# default UserEditForm / UserCreationForm. Do not set WAGTAIL_USER_* (deprecated
# in Wagtail 6.x, removed in 7); for custom fields/forms, subclass UserViewSet
# and set user_viewset on the Wagtail users app config.

# Wagtail automatically uses the AUTH_USER_MODEL specified above
# Both Django admin and Wagtail admin share the same authentication
# Users can access both admin interfaces based on their permissions

# Password required for private pages
WAGTAIL_PASSWORD_MANAGEMENT_ENABLED = True
WAGTAIL_PASSWORD_REQUIRED_TEMPLATE = "wagtailcore/password_required.html"

# Allowed file extensions for Wagtail documents
WAGTAILDOCS_EXTENSIONS = [
    "csv",
    "docx",
    "key",
    "odt",
    "pdf",
    "pptx",
    "rtf",
    "txt",
    "xlsx",
    "zip",
]

# Wagtail SEO Configuration
SEO_JS_ENABLED = False  # Disable JavaScript SEO checks for better performance
SEO_TWITTER_CARD_TYPE = "summary_large_image"  # Default Twitter card type
SEO_DEFAULT_IMAGE = None  # Will be set per environment if needed

# TOEFL Practice sidecar (partner launch + HMAC webhook). Does not write Profile.toefl_score.
TOEFL_API_BASE_URL = env("TOEFL_API_BASE_URL", default="")
TOEFL_API_KEY = env("TOEFL_API_KEY", default="")
TOEFL_SIGNING_SECRET = env("TOEFL_SIGNING_SECRET", default="")
TOEFL_PUBLIC_BASE_URL = env("TOEFL_PUBLIC_BASE_URL", default="")
TOEFL_CALLBACK_URL = env(
    "TOEFL_CALLBACK_URL", default="http://web:8000/api/toefl/webhook/"
)
TOEFL_RETURN_URL = env("TOEFL_RETURN_URL", default="")
TOEFL_DEFAULT_EXAM_CODE = env("TOEFL_DEFAULT_EXAM_CODE", default="director_extracted")

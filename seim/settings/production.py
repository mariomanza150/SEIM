"""
Production settings for SEIM project.

This file contains settings specific to the production environment.
"""

import os
from urllib.parse import urlparse, urlunparse

from core.observability import (
    attach_rotating_file_handler,
    init_sentry,
    logging_config,
    own_origin_targets,
    resolve_log_file_path,
)

from .base import *
from .hosting import (
    CLOUDFLARE_CORS_ORIGIN_REGEX,
    TAILSCALE_CORS_ORIGIN_REGEX,
    csrf_origins_with_tls_proxies,
    resolve_production_allowed_hosts,
)
from .virus_scanner import resolve_virus_scanner_type


def _docker_compose_redis_host_to_localhost(url: str) -> str:
    """Map Compose hostname *redis* to loopback when the process runs on the host OS (not in a container)."""
    if not url or os.path.exists("/.dockerenv"):
        return url
    u = urlparse(url)
    if (u.scheme or "").lower() not in ("redis", "rediss"):
        return url
    if u.hostname != "redis":
        return url
    port = u.port or 6379
    auth = ""
    if u.username or u.password:
        if u.username:
            auth = u.username
            if u.password:
                auth += f":{u.password}"
        else:
            auth = f":{u.password}"
        auth += "@"
    return urlunparse(
        (u.scheme, f"{auth}127.0.0.1:{port}", u.path, u.params, u.query, u.fragment)
    )


def _docker_compose_postgres_service_to_localhost(url: str) -> str:
    """Map Compose hostname *db* to loopback when the process runs on the host OS (not in a container)."""
    if not url or os.path.exists("/.dockerenv"):
        return url
    u = urlparse(url)
    scheme = (u.scheme or "").lower()
    if scheme not in ("postgres", "postgresql", "pgsql", "postgis"):
        return url
    if u.hostname != "db":
        return url
    published = env.int("DATABASE_PUBLISHED_PORT", default=5434)
    inner_port = u.port or 5432
    port_on_host = published if inner_port == 5432 else inner_port
    auth = ""
    if u.username or u.password:
        if u.username:
            auth = u.username
            if u.password:
                auth += f":{u.password}"
        else:
            auth = f":{u.password}"
        auth += "@"
    return urlunparse(
        (
            u.scheme,
            f"{auth}127.0.0.1:{port_on_host}",
            u.path,
            u.params,
            u.query,
            u.fragment,
        )
    )


# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = False

# Fail closed: production settings are real prod unless DEPLOY_TIER says otherwise
# (test stacks set DEPLOY_TIER=test explicitly).
DEPLOY_TIER = env("DEPLOY_TIER", default="production").strip().lower()

# Prefer Sec-WebSocket-Protocol JWT; query-string tokens end up in logs/history.
# Opt in explicitly if a legacy client still needs ?token=.
WEBSOCKET_ALLOW_QUERY_JWT = env.bool("WEBSOCKET_ALLOW_QUERY_JWT", default=False)

# Virus scanner: no silent mock default on production-like tiers.
VIRUS_SCANNER_TYPE = resolve_virus_scanner_type(deploy_tier=DEPLOY_TIER)
VIRUS_SCAN_FAIL_SECURE = env.bool("VIRUS_SCAN_FAIL_SECURE", default=True)

# Legacy flag: ``/media/`` is always registered on the ACL-guarded Django view.
# Keep True for single-container / Cloudflare Tunnel stacks without nginx so
# operators know Django is the media front door. With nginx, set
# USE_X_ACCEL_REDIRECT=1 and proxy ``/media/`` to Django (see nginx/nginx.conf).
SERVE_MEDIA = env.bool("SERVE_MEDIA", default=False)
USE_X_ACCEL_REDIRECT = env.bool("USE_X_ACCEL_REDIRECT", default=False)

# Trust X-Forwarded-Proto/Host from Tailscale Serve or another TLS terminator.
_use_tls_proxy = env.bool("USE_TLS_PROXY_HEADERS", default=False)
_use_request_host_site = env.bool("USE_REQUEST_HOST_FOR_SITE", default=_use_tls_proxy)
if _use_tls_proxy:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    USE_X_FORWARDED_HOST = True

# Fail closed: require an explicit host list. ALLOW_ANY_HOST / "*" are rejected.
ALLOWED_HOSTS = resolve_production_allowed_hosts(use_tls_proxy=_use_tls_proxy)

if _use_request_host_site:
    _middleware = list(MIDDLEWARE)
    _insert_at = 1
    for _i, _mw in enumerate(_middleware):
        if _mw.endswith("SecurityMiddleware"):
            _insert_at = _i + 1
            break
    _middleware.insert(_insert_at, "core.request_host.RequestHostWagtailSiteMiddleware")
    MIDDLEWARE = _middleware

# Database (rewrite Docker service hostname when running on the host; see env.example)
DATABASES = {
    "default": env.db_url_config(
        _docker_compose_postgres_service_to_localhost(env("DATABASE_URL"))
    )
}
# Persistent connections with health checks: recycle after CONN_MAX_AGE, and
# drop stale sockets (e.g. Postgres restart) before reuse instead of raising
# OperationalError: server closed the connection unexpectedly.
DATABASES["default"]["CONN_MAX_AGE"] = env.int("CONN_MAX_AGE", default=60)
DATABASES["default"]["CONN_HEALTH_CHECKS"] = env.bool(
    "CONN_HEALTH_CHECKS", default=True
)
# libpq TCP keepalives so idle pooled connections are less likely to be dropped
# silently by middleboxes / Postgres before Django reuses them.
_db_options = DATABASES["default"].setdefault("OPTIONS", {})
_db_options.setdefault("keepalives", 1)
_db_options.setdefault("keepalives_idle", env.int("DB_KEEPALIVES_IDLE", default=30))
_db_options.setdefault(
    "keepalives_interval", env.int("DB_KEEPALIVES_INTERVAL", default=10)
)
_db_options.setdefault("keepalives_count", env.int("DB_KEEPALIVES_COUNT", default=5))

# Redis/Celery config
REDIS_URL = _docker_compose_redis_host_to_localhost(env("REDIS_URL"))
CELERY_BROKER_URL = _docker_compose_redis_host_to_localhost(env("CELERY_BROKER_URL"))
CELERY_RESULT_BACKEND = _docker_compose_redis_host_to_localhost(
    env("CELERY_RESULT_BACKEND")
)

# Django Caching Configuration (django_redis — matches dev; Django's RedisCache
# does not accept the same OPTIONS shape as django_redis.)
CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": REDIS_URL,
        "OPTIONS": {
            "CLIENT_CLASS": "django_redis.client.DefaultClient",
            "SERIALIZER": "django_redis.serializers.json.JSONSerializer",
            "CONNECTION_POOL_KWARGS": {
                "max_connections": 100,
                "retry_on_timeout": True,
            },
            "SOCKET_CONNECT_TIMEOUT": 5,
            "SOCKET_TIMEOUT": 5,
        },
        "KEY_PREFIX": "seim",
        "TIMEOUT": 300,  # 5 minutes default
    },
    "sessions": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": REDIS_URL,
        "OPTIONS": {
            "CLIENT_CLASS": "django_redis.client.DefaultClient",
            "SERIALIZER": "django_redis.serializers.json.JSONSerializer",
        },
        "KEY_PREFIX": "seim_session",
        "TIMEOUT": 3600,  # 1 hour for sessions
    },
    "api": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": REDIS_URL,
        "OPTIONS": {
            "CLIENT_CLASS": "django_redis.client.DefaultClient",
            "SERIALIZER": "django_redis.serializers.json.JSONSerializer",
        },
        "KEY_PREFIX": "seim_api",
        "TIMEOUT": 600,  # 10 minutes for API responses
    },
    "analytics": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": REDIS_URL,
        "OPTIONS": {
            "CLIENT_CLASS": "django_redis.client.DefaultClient",
            "SERIALIZER": "django_redis.serializers.json.JSONSerializer",
        },
        "KEY_PREFIX": "seim_analytics",
        "TIMEOUT": 1800,  # 30 minutes for analytics data
    },
}

# Session Configuration with Redis
SESSION_ENGINE = "django.contrib.sessions.backends.cache"
SESSION_CACHE_ALIAS = "sessions"
SESSION_COOKIE_AGE = 3600  # 1 hour
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_SAVE_EVERY_REQUEST = True

# Cache Middleware Configuration
CACHE_MIDDLEWARE_SECONDS = 300  # 5 minutes
CACHE_MIDDLEWARE_KEY_PREFIX = "seim"
CACHE_MIDDLEWARE_ALIAS = "default"

# Full-page cache stores HttpResponse objects and is incompatible with the
# JSON Redis serializer. Disabled by default; opt in only with a non-JSON cache.
if not env.bool("DISABLE_PAGE_CACHE_MIDDLEWARE", default=True):
    MIDDLEWARE = (
        [
            "django.middleware.cache.UpdateCacheMiddleware",  # Must be first
        ]
        + MIDDLEWARE
        + [
            "django.middleware.cache.FetchFromCacheMiddleware",  # Must be last
        ]
    )

# AWS S3 config
AWS_ACCESS_KEY_ID = env("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY = env("AWS_SECRET_ACCESS_KEY")
AWS_STORAGE_BUCKET_NAME = env("AWS_STORAGE_BUCKET_NAME")

# Email Configuration
EMAIL_BACKEND = env("EMAIL_BACKEND")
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

_smtp_selected = EMAIL_BACKEND == "django.core.mail.backends.smtp.EmailBackend" or (
    EMAIL_BACKEND == "core.email.backends.RateLimitedEmailBackend"
    and EMAIL_DELIVERY_BACKEND == "django.core.mail.backends.smtp.EmailBackend"
)
if _smtp_selected:
    EMAIL_HOST = env("EMAIL_HOST")
    EMAIL_PORT = env.int("EMAIL_PORT")
    EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS")
    EMAIL_HOST_USER = env("EMAIL_HOST_USER")
    EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD")
    DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL")

# For AWS SES (production)
_ses_selected = EMAIL_BACKEND == "django_ses.SESBackend" or (
    EMAIL_BACKEND == "core.email.backends.RateLimitedEmailBackend"
    and EMAIL_DELIVERY_BACKEND == "django_ses.SESBackend"
)
if _ses_selected:
    AWS_SES_REGION_NAME = env("AWS_SES_REGION_NAME")
    AWS_SES_ACCESS_KEY_ID = env("AWS_SES_ACCESS_KEY_ID")
    AWS_SES_SECRET_ACCESS_KEY = env("AWS_SES_SECRET_ACCESS_KEY")
    DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL")

# Microsoft Graph (personal Microsoft / Hotmail via OAuth2 device code)
_graph_selected = EMAIL_BACKEND == "core.email.backends.MicrosoftGraphEmailBackend" or (
    EMAIL_BACKEND == "core.email.backends.RateLimitedEmailBackend"
    and EMAIL_DELIVERY_BACKEND == "core.email.backends.MicrosoftGraphEmailBackend"
)
if _graph_selected:
    MS_GRAPH_CLIENT_ID = env("MS_GRAPH_CLIENT_ID")
    MS_GRAPH_CLIENT_SECRET = env("MS_GRAPH_CLIENT_SECRET", default="")
    MS_GRAPH_TENANT = env("MS_GRAPH_TENANT", default="consumers")
    MS_GRAPH_REFRESH_TOKEN = env("MS_GRAPH_REFRESH_TOKEN")
    DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL")

# CORS Configuration (strict for production)
CORS_ALLOW_ALL_ORIGINS = False  # Never allow all origins in production!
CORS_ALLOWED_ORIGINS = env.list(
    "CORS_ALLOWED_ORIGINS",
    default=[],  # Must be explicitly set in production
)
CORS_ALLOWED_ORIGIN_REGEXES = env.list("CORS_ALLOWED_ORIGIN_REGEXES", default=[])

# CSRF Configuration
CSRF_TRUSTED_ORIGINS = env.list(
    "CSRF_TRUSTED_ORIGINS",
    default=[],  # Must be explicitly set in production
)

if _use_tls_proxy:
    CSRF_TRUSTED_ORIGINS = csrf_origins_with_tls_proxies(CSRF_TRUSTED_ORIGINS)
    CORS_ALLOWED_ORIGIN_REGEXES = list(CORS_ALLOWED_ORIGIN_REGEXES)
    for _cors_re in (TAILSCALE_CORS_ORIGIN_REGEX, CLOUDFLARE_CORS_ORIGIN_REGEX):
        if _cors_re not in CORS_ALLOWED_ORIGIN_REGEXES:
            CORS_ALLOWED_ORIGIN_REGEXES.append(_cors_re)

# Security Settings (strict for production; env-overridable for local-prod / TLS proxies)
CSRF_COOKIE_SECURE = env.bool("CSRF_COOKIE_SECURE", default=True)
SESSION_COOKIE_SECURE = env.bool("SESSION_COOKIE_SECURE", default=True)
# Off by default: TLS usually terminates at the reverse proxy. Enable when Django
# itself should redirect HTTP→HTTPS (and set USE_TLS_PROXY_HEADERS if proxied).
SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=False)
# Keep plain-HTTP liveness/readiness probes working even when redirect is on.
SECURE_REDIRECT_EXEMPT = [
    r"^health/$",
    r"^health/live/$",
]
# Start conservative; raise toward 31536000 once HTTPS is stable in production.
SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=3600)
SECURE_HSTS_INCLUDE_SUBDOMAINS = env.bool(
    "SECURE_HSTS_INCLUDE_SUBDOMAINS", default=True
)
# Keep preload opt-in; do not submit to the HSTS preload list until intentional.
SECURE_HSTS_PRELOAD = env.bool("SECURE_HSTS_PRELOAD", default=False)
SECURE_BROWSER_XSS_FILTER = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"

# Logging for production: JSON lines on stdout; optional rotating file via LOG_FILE/LOG_DIR
LOGGING = logging_config(fmt=LOG_FORMAT, level=LOG_LEVEL)
LOG_FILE = env("LOG_FILE", default="")
LOG_DIR = env("LOG_DIR", default="")
_resolved_log_file = resolve_log_file_path(LOG_FILE, LOG_DIR)
if _resolved_log_file:
    LOG_FILE = _resolved_log_file
    attach_rotating_file_handler(
        LOGGING,
        filename=LOG_FILE,
        level=LOG_LEVEL,
        max_bytes=env.int("LOG_FILE_MAX_BYTES", default=10 * 1024 * 1024),
        backup_count=env.int("LOG_FILE_BACKUP_COUNT", default=5),
    )

init_sentry(
    dsn=SENTRY_DSN,
    environment=SENTRY_ENVIRONMENT,
    release=VERSION,
    traces_sample_rate=SENTRY_TRACES_SAMPLE_RATE,
    sample_rate=SENTRY_SAMPLE_RATE,
    logs_level=SENTRY_LOGS_LEVEL,
    trace_propagation_targets=SENTRY_TRACE_PROPAGATION_TARGETS
    or own_origin_targets(FRONTEND_BASE_URL),
)

# Same E2E hatch as development.py. Use DISABLE_THROTTLE_E2E=1 explicitly
# (ALLOW_ANY_HOST no longer bypasses throttles or host checks).
if os.environ.get("DISABLE_THROTTLE_E2E"):
    REST_FRAMEWORK["DEFAULT_THROTTLE_CLASSES"] = []

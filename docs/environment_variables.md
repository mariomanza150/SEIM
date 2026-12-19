# SEIM Environment Variables Reference

## Overview
This document provides a comprehensive reference for all environment variables used in SEIM (Student Exchange Information Manager). These variables control application behavior, security, and external service connections.

---

## 🚀 **Quick Setup**

### **Copy Environment Template:**
```bash
# Copy the example file
cp env.example .env

# Edit with your values
nano .env
```

### **Required Variables:**
```bash
# Minimum required for development
DJANGO_ENV=dev
SECRET_KEY=your-secret-key-here
DATABASE_URL=postgresql://user:password@localhost:5432/seim_db
REDIS_URL=redis://localhost:6379/0
```

---

## 📋 **Environment Variables by Category**

### **🔧 Django Configuration**

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `DJANGO_ENV` | ✅ | `dev` | Environment type: `dev`, `test`, `production` |
| `SECRET_KEY` | ✅ | - | Django secret key for cryptographic signing |
| `DEBUG` | ❌ | `True` (dev) | Enable Django debug mode |
| `DJANGO_ALLOWED_HOSTS` | ✅ (production settings) | — | Comma-separated allowed hosts. Required and fail-closed under `seim.settings.production`. Wildcard `*` is rejected. |
| `ALLOWED_HOSTS` | ❌ | — | Legacy alias for `DJANGO_ALLOWED_HOSTS` (used only when the preferred var is unset) |
| `CSRF_TRUSTED_ORIGINS` | ❌ | - | Comma-separated list of trusted origins for CSRF |
| `FRONTEND_BASE_URL` | ❌ | `http://localhost:8001` | Fallback public SPA origin for email links. Registration, resend-verification, and password-reset emails use the current request host when available (so Cloudflare Tunnel / Tailscale URLs work without a restart). |

#### **Examples:**
```bash
# Development
DJANGO_ENV=dev
SECRET_KEY=django-insecure-your-secret-key-here
DEBUG=True
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1

# Production
DJANGO_ENV=production
SECRET_KEY=your-super-secure-production-secret-key
DEBUG=False
DJANGO_ALLOWED_HOSTS=example.com,www.example.com
CSRF_TRUSTED_ORIGINS=https://example.com,https://www.example.com
```

### **🗄️ Database Configuration**

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `DATABASE_URL` | ✅ | - | PostgreSQL connection string |
| `DB_HOST` | ❌ | `localhost` | Database host |
| `DB_PORT` | ❌ | `5432` | Database port |
| `DB_NAME` | ❌ | `seim_db` | Database name |
| `DB_USER` | ❌ | `postgres` | Database username |
| `DB_PASSWORD` | ❌ | `postgres` | Database password |

#### **Database URL Format:**
```bash
# PostgreSQL URL format
DATABASE_URL=postgresql://username:password@host:port/database_name

# Examples:
DATABASE_URL=postgresql://seim_user:password123@localhost:5432/seim_db
DATABASE_URL=postgresql://postgres:postgres@db:5432/seim_db
```

#### **Individual Database Variables:**
```bash
# Alternative to DATABASE_URL
DB_HOST=localhost
DB_PORT=5432
DB_NAME=seim_db
DB_USER=seim_user
DB_PASSWORD=secure_password
```

### **🔴 Redis Configuration**

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `REDIS_URL` | ✅ | - | Redis connection string |
| `REDIS_HOST` | ❌ | `localhost` | Redis host |
| `REDIS_PORT` | ❌ | `6379` | Redis port |
| `REDIS_DB` | ❌ | `0` | Redis database number |
| `REDIS_PASSWORD` | ❌ | - | Redis password (if required) |

#### **Redis URL Format:**
```bash
# Redis URL format
REDIS_URL=redis://[:password@]host[:port][/db-number]

# Examples:
REDIS_URL=redis://localhost:6379/0
REDIS_URL=redis://:password@redis:6379/1
REDIS_URL=redis://redis:6379/0
```

### **📧 Email Configuration**

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `EMAIL_BACKEND` | ❌ | `console` | Email backend: `console`, `smtp`, `ses`, `core.email.backends.MicrosoftGraphEmailBackend`, or `core.email.backends.RateLimitedEmailBackend` |
| `EMAIL_DELIVERY_BACKEND` | ❌ | `django.core.mail.backends.smtp.EmailBackend` | Real delivery backend used when `EMAIL_BACKEND` is `RateLimitedEmailBackend` |
| `EMAIL_DAILY_LIMIT` | ❌ | `90` | Max sends per quota day (`0` disables). Keep below provider daily cap (e.g. 100) |
| `EMAIL_PRIORITY_RESERVE` | ❌ | `15` | Slice of the daily limit reserved for high-priority auth/security mail. Normal mail may use up to `EMAIL_DAILY_LIMIT - EMAIL_PRIORITY_RESERVE` (clamped if reserve ≥ daily) |
| `EMAIL_MONTHLY_LIMIT` | ❌ | `2850` | Max sends per quota-timezone calendar month (`0` disables). Keep below provider monthly cap (e.g. 3000) |
| `EMAIL_MIN_INTERVAL_SECONDS` | ❌ | `0.6` | Minimum gap between sends across web + Celery workers (`0` disables). Keeps traffic under ~2 req/s |
| `EMAIL_QUOTA_RESET_TIMEZONE` | ❌ | `UTC` | Timezone for daily/monthly quota boundaries (align with provider reset, usually `UTC`) |
| `EMAIL_DEFERRED_MAX_RETRIES` | ❌ | `5` | Max transient-error retries for `DeferredEmail` rows before `failed` |
| `EMAIL_HOST` | ❌ | - | SMTP server host |
| `EMAIL_PORT` | ❌ | `587` | SMTP server port |
| `EMAIL_USE_TLS` | ❌ | `True` | Use TLS encryption |
| `EMAIL_HOST_USER` | ❌ | - | SMTP username |
| `EMAIL_HOST_PASSWORD` | ❌ | - | SMTP password |
| `DEFAULT_FROM_EMAIL` | ❌ | `noreply@seim.local` | Default sender email |
| `MS_GRAPH_CLIENT_ID` | when Graph | - | Azure app (public client) application (client) ID |
| `MS_GRAPH_CLIENT_SECRET` | ❌ | empty | Optional; public clients usually omit this |
| `MS_GRAPH_TENANT` | ❌ | `consumers` | Authority tenant (`consumers` for personal Microsoft accounts) |
| `MS_GRAPH_REFRESH_TOKEN` | when Graph | - | Bootstrap refresh token (rotated tokens persist in Redis/Django cache) |

Graph settings are loaded in `development.py` / `production.py` **only** when `EMAIL_BACKEND` (or `EMAIL_DELIVERY_BACKEND` under the rate-limited wrapper) is `core.email.backends.MicrosoftGraphEmailBackend`.

#### **Rate-limited backend (provider free-tier caps)**

Use the wrapping backend in production so all Django mail (`send_mail`, `EmailMessage`, auth mail, digests, etc.) shares one persistent quota + outbox:

```bash
EMAIL_BACKEND=core.email.backends.RateLimitedEmailBackend
EMAIL_DELIVERY_BACKEND=django.core.mail.backends.smtp.EmailBackend
# or: EMAIL_DELIVERY_BACKEND=core.email.backends.MicrosoftGraphEmailBackend
EMAIL_DAILY_LIMIT=90
EMAIL_PRIORITY_RESERVE=15
EMAIL_MONTHLY_LIMIT=2850
EMAIL_MIN_INTERVAL_SECONDS=0.6
EMAIL_QUOTA_RESET_TIMEZONE=UTC
EMAIL_DEFERRED_MAX_RETRIES=5
```

**Priority headroom:** set `X-SEIM-Email-Priority: high` on a message (stripped before delivery). SEIM marks email-verification and password-reset notifications as high priority automatically. Normal mail stops at `daily - reserve` (default 75/day); high-priority auth mail can still use the reserved slice up to `EMAIL_DAILY_LIMIT`. Overflow is stored in `DeferredEmail` and drained by Celery Beat task `drain_deferred_emails` every 5 minutes after the next `00:01` quota-timezone boundary (or 1st of next month if the monthly cap was hit). Ops: `python manage.py email_quota_status`. Dev/test defaults leave `EMAIL_BACKEND` unchanged so existing suites stay fast unless you opt in.

#### **Email Backend Examples:**

**Console Backend (Development):**
```bash
EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend
```

**SMTP Backend (Gmail):**
```bash
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=your-email@gmail.com
EMAIL_HOST_PASSWORD=your-app-password
DEFAULT_FROM_EMAIL=noreply@yourdomain.com
```

**AWS SES Backend:**
```bash
EMAIL_BACKEND=django_ses.SESBackend
AWS_SES_REGION_NAME=us-east-1
AWS_SES_ACCESS_KEY_ID=your-access-key
AWS_SES_SECRET_ACCESS_KEY=your-secret-key
```

**Microsoft Graph (personal Microsoft / Hotmail):**

Hotmail consumer SMTP AUTH often returns `535 5.7.139 SmtpClientAuthentication disabled`. Use Graph `POST /v1.0/me/sendMail` with delegated OAuth2 instead:

1. Azure app registration: **Accounts in any organizational directory and personal Microsoft accounts** or **Personal Microsoft accounts only**; treat as a **public client**; enable **Allow public client flows**; add delegated permissions **Mail.Send** and **offline_access**.
2. Obtain a refresh token (prints URL + user code only; writes a gitignored file by default):

```bash
python manage.py ms_graph_device_code
# or: python manage.py ms_graph_device_code --print-token
```

3. Set env (example):

```bash
EMAIL_BACKEND=core.email.backends.MicrosoftGraphEmailBackend
MS_GRAPH_CLIENT_ID=your-azure-app-client-id
# MS_GRAPH_CLIENT_SECRET=   # optional
MS_GRAPH_TENANT=consumers
MS_GRAPH_REFRESH_TOKEN=paste-from-device-code-output
DEFAULT_FROM_EMAIL=you@hotmail.com
```

Rotated refresh tokens are stored in Django cache (Redis via django-redis in prod). Do not log tokens. After changing prod env, recreate `web` / `celery` / `celery-beat` (keep the Redis volume so the cached refresh token survives).

If token refresh returns a non-recoverable 4xx (for example `invalid_grant`), SEIM sets a reconnect-required flag in cache, stops further refresh/send attempts, marks `/health/` check `ms_graph` as error (overall `degraded`), and shows a staff ops notice. Re-run `python manage.py ms_graph_device_code` (or update `MS_GRAPH_REFRESH_TOKEN` and recreate services) to clear the flag. Transient 5xx / network / `429` failures do not set the flag.

### **☁️ AWS Configuration**

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `USE_S3` | ❌ | `false` (dev) / `true` (AWS profiles) | Prefer S3 for private media (presigned uploads) |
| `AWS_ACCESS_KEY_ID` | ❌ | - | AWS access key (or use EC2 instance role) |
| `AWS_SECRET_ACCESS_KEY` | ❌ | - | AWS secret key |
| `AWS_STORAGE_BUCKET_NAME` | ❌ | - | S3 bucket for private student documents |
| `AWS_BACKUP_BUCKET` | ❌ | - | Private S3 bucket for `scripts/backup_db_s3.sh` dumps |
| `AWS_S3_REGION_NAME` | ❌ | `us-east-1` | AWS region (AWS profiles use us-east-1) |
| `AWS_S3_CUSTOM_DOMAIN` | ❌ | - | Custom S3 domain |
| `AWS_DEFAULT_ACL` | ❌ | `private` | Default ACL for S3 objects |

#### **AWS S3 Configuration:**
```bash
# Private media (see docs/deployment.md)
USE_S3=true
AWS_ACCESS_KEY_ID=your-aws-access-key
AWS_SECRET_ACCESS_KEY=your-aws-secret-key
AWS_STORAGE_BUCKET_NAME=seim-media-bucket
AWS_BACKUP_BUCKET=seim-backup-bucket
AWS_S3_REGION_NAME=us-east-1
AWS_DEFAULT_ACL=private
```

AWS deployment env templates: `env.lean.example` (Ultra-Lean), `env.prod.example` (Minimum / Recommended).

### **🔧 Celery Configuration**

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `CELERY_BROKER_URL` | ❌ | `REDIS_URL` | Celery broker URL |
| `CELERY_RESULT_BACKEND` | ❌ | `REDIS_URL` | Celery result backend |
| `CELERY_TASK_ALWAYS_EAGER` | ❌ | `False` | Run tasks synchronously (dev) |
| `CELERY_TASK_EAGER_PROPAGATES` | ❌ | `True` | Propagate exceptions in eager mode |

#### **Celery Configuration Examples:**
```bash
# Development (synchronous tasks)
CELERY_TASK_ALWAYS_EAGER=True
CELERY_TASK_EAGER_PROPAGATES=True

# Production (asynchronous tasks)
CELERY_BROKER_URL=redis://redis:6379/0
CELERY_RESULT_BACKEND=redis://redis:6379/0
```

### **🔐 Security Configuration**

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `SECURE_SSL_REDIRECT` | ❌ | `False` | Redirect HTTP to HTTPS |
| `SESSION_COOKIE_SECURE` | ❌ | `False` | Secure session cookies |
| `CSRF_COOKIE_SECURE` | ❌ | `False` | Secure CSRF cookies |
| `SECURE_BROWSER_XSS_FILTER` | ❌ | `False` | Enable XSS filter |
| `SECURE_CONTENT_TYPE_NOSNIFF` | ❌ | `False` | Prevent MIME sniffing |
| `X_FRAME_OPTIONS` | ❌ | `DENY` | X-Frame-Options header |
| `USE_TLS_PROXY_HEADERS` | ❌ | `False` | Trust `X-Forwarded-Proto` / `X-Forwarded-Host` from Tailscale Serve or another TLS terminator |
| `USE_REQUEST_HOST_FOR_SITE` | ❌ | follows `USE_TLS_PROXY_HEADERS` | Build Wagtail absolute URLs from the current Host instead of `localhost` |
| `ALLOW_ANY_HOST` | ❌ | removed | **Removed.** Production settings reject `*` and ignore this flag. Set explicit `DJANGO_ALLOWED_HOSTS` instead. |

#### **Security Configuration Examples:**
```bash
# Development
SECURE_SSL_REDIRECT=False
SESSION_COOKIE_SECURE=False
CSRF_COOKIE_SECURE=False

# Production
SECURE_SSL_REDIRECT=True
SESSION_COOKIE_SECURE=True
CSRF_COOKIE_SECURE=True
SECURE_BROWSER_XSS_FILTER=True
SECURE_CONTENT_TYPE_NOSNIFF=True
X_FRAME_OPTIONS=DENY

# Local-prod behind Tailscale Serve (HTTPS to clients, HTTP to Gunicorn)
USE_TLS_PROXY_HEADERS=1
USE_REQUEST_HOST_FOR_SITE=1
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,.ts.net
CSRF_TRUSTED_ORIGINS=http://localhost:8020,https://*.ts.net
```

### **🏛 Institution branding (white-label)**

UAdeC is the default/example theme. Override to run SEIM for another institution. Full guide: [white_labeling.md](white_labeling.md).

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `INSTITUTION_SLUG` | ❌ | `uadec` | Branding pack folder under `branding\` |
| `INSTITUTION_NAME` | ❌ | Universidad Autónoma de Coahuila | Footer / legal name |
| `INSTITUTION_SHORT_NAME` | ❌ | UAdeC | Short label in CMS chrome |
| `INSTITUTION_TAGLINE` | ❌ | Intercambio Académico | Title suffix |
| `INSTITUTION_DEPARTMENT` | ❌ | Dirección de Intercambio Académico | Footer + homepage hero |
| `INSTITUTION_LOCATION` | ❌ | Saltillo, Coahuila, México | Footer location |
| `INSTITUTION_WEBSITE` | ❌ | https://www.uadec.mx/ | Footer link and asset download source |
| `INSTITUTION_EMAIL` | ❌ | relaciones.internacionales@uadec.edu.mx | Seed / contact email |
| `INSTITUTION_PHONE` | ❌ | 844 415 3077 \| 844 416 9995 | Seed / contact phone |
| `INSTITUTION_ADDRESS` | ❌ | Lic. Salvador González Lobo s/n (HTML) | Seed postal address |
| `INSTITUTION_LOGO_URL` | ❌ | `/static/uadec/logos/institution-logo.png` | Navbar crest (downloaded, not committed) |
| `INSTITUTION_THEME_CSS` | ❌ | `uadec/theme.css` | CMS theme stylesheet under `branding\` |
| `INSTITUTION_CONFIG_FILE` | ❌ | `branding/institution.json` | JSON overlay (env still wins) |
| `TENANT_CONFIG_FILE` | ❌ | `tenant_config.json` | Root tenant overlay (wins over institution.json) |
| `BRAND_PRIMARY` | ❌ | `#2E5790` | CMS primary color |
| `BRAND_ACCENT` | ❌ | `#BF9B4C` | CMS accent color |
| `WAGTAIL_SITE_NAME` | ❌ | `SEIM - {short name}` | Wagtail admin site name |

### **🎨 Frontend Configuration**

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `STATIC_URL` | ❌ | `/static/` | Static files URL prefix |
| `STATIC_ROOT` | ❌ | `staticfiles/` | Static files collection directory |
| `MEDIA_URL` | ❌ | `/media/` | Media files URL prefix |
| `MEDIA_ROOT` | ❌ | `media/` | Media files storage directory |
| `USE_X_ACCEL_REDIRECT` | ❌ | `False` | When `True`, Django returns `X-Accel-Redirect` for authorized media (nginx `/internal_media/`). Required for production nginx ACL. |
| `SERVE_MEDIA` | ❌ | `False` | Legacy flag; `/media/` is always registered on the ACL-guarded Django view. |

#### **Static/Media Configuration:**
```bash
# Development
STATIC_URL=/static/
STATIC_ROOT=staticfiles/
MEDIA_URL=/media/
MEDIA_ROOT=media/

# Production (nginx ACL + X-Accel-Redirect)
USE_X_ACCEL_REDIRECT=1
# Protected uploads are never world-readable aliases under /media/documents/

# Production (with CDN for public static only — keep private uploads ACL-gated)
STATIC_URL=https://cdn.yourdomain.com/static/
MEDIA_URL=/media/
```

### **📊 Logging Configuration**

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `LOG_LEVEL` | ❌ | `INFO` | Logging level |
| `LOG_FORMAT` | ❌ | `json` (production), `text` (development) | `json` = one JSON object per line on stdout (`ts`, `level`, `logger`, `msg`, `request_id`, extras) |
| `LOG_FILE` | ❌ | (empty) | When set, also write to this path with a size-based rotating file handler (keeps `LOG_FILE_BACKUP_COUNT` backups). Prefer a distinct file per process (web / celery / beat) to avoid rotation races. |
| `LOG_DIR` | ❌ | (empty) | If `LOG_FILE` is empty and `LOG_DIR` is set, logs go to `{LOG_DIR}/seim.log`. |
| `LOG_FILE_MAX_BYTES` | ❌ | `10485760` (10 MiB) | Max size per log file before rotation |
| `LOG_FILE_BACKUP_COUNT` | ❌ | `5` | Number of rotated backups to keep |
| `SENTRY_DSN` | ❌ | - | Sentry/GlitchTip DSN; unset disables error tracking |
| `SENTRY_ENVIRONMENT` | ❌ | `DJANGO_ENV` | Environment tag on events |
| `SENTRY_RELEASE` | ❌ | `1.0.0` | Release tag on events and `version` in `/health/` (set to the deployed git SHA or tag) |

#### **Logging Examples:**
```bash
# Development
LOG_LEVEL=DEBUG
LOG_FILE=logs/seim.log

# Production with Sentry
LOG_LEVEL=WARNING
SENTRY_DSN=https://your-sentry-dsn@sentry.io/project-id
```

#### **Local-prod persistent logs**

`docker-compose.local-prod.yml` mounts named volume `logs_prod_volume` at `/app/logs` and sets a distinct `LOG_FILE` per process (`web.log`, `celery.log`, `celery-beat.log`) so rotation does not race across containers. Logs survive `docker compose up` recreates. Document type / template / upload actions also emit structured lines on logger `seim.audit` (ids and outcomes only).

---

## 🌍 **Environment-Specific Configurations**

### **Development Environment**
```bash
# .env.development
DJANGO_ENV=dev
DEBUG=True
SECRET_KEY=django-insecure-dev-secret-key
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/seim_dev
REDIS_URL=redis://localhost:6379/0
EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend
CELERY_TASK_ALWAYS_EAGER=True
LOG_LEVEL=DEBUG
```

### **Testing Environment**
```bash
# .env.test
DJANGO_ENV=test
DEBUG=False
SECRET_KEY=test-secret-key
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/seim_test
REDIS_URL=redis://localhost:6379/1
EMAIL_BACKEND=django.core.mail.backends.locmem.EmailBackend
CELERY_TASK_ALWAYS_EAGER=True
LOG_LEVEL=WARNING
```

### **Production Environment**
```bash
# .env.production
DJANGO_ENV=production
DEBUG=False
SECRET_KEY=your-super-secure-production-secret-key
DATABASE_URL=postgresql://seim_user:secure_password@db:5432/seim_prod
REDIS_URL=redis://redis:6379/0
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=your-email@gmail.com
EMAIL_HOST_PASSWORD=your-app-password
DEFAULT_FROM_EMAIL=noreply@yourdomain.com
SECURE_SSL_REDIRECT=True
SESSION_COOKIE_SECURE=True
CSRF_COOKIE_SECURE=True
LOG_LEVEL=WARNING
```

---

## 🔧 **Configuration Management**

### **Loading Environment Variables**

#### **Using python-dotenv:**
```python
# settings/base.py
import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Use environment variables
SECRET_KEY = os.getenv('SECRET_KEY')
DEBUG = os.getenv('DEBUG', 'False').lower() == 'true'
```

#### **Using django-environ:**
```python
# settings/base.py
import environ

env = environ.Env()

# Read .env file
environ.Env.read_env()

# Use environment variables
SECRET_KEY = env('SECRET_KEY')
DEBUG = env.bool('DEBUG', default=False)
DATABASE_URL = env.db('DATABASE_URL')
```

### **Environment File Priority**
1. `.env.local` (highest priority)
2. `.env.{environment}` (e.g., `.env.production`)
3. `.env` (default)
4. System environment variables

### **Secret Management**

#### **Generate Secret Key:**
```bash
# Generate Django secret key
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"

# Or use Django shell
docker-compose exec web python manage.py shell -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

#### **Secure Secret Storage:**
```bash
# Use environment-specific files
cp .env .env.production
# Edit .env.production with production values

# Use .env.local for local overrides
cp .env .env.local
# Edit .env.local with local changes
```

---

## 🚨 **Security Best Practices**

### **Required for Production**
```bash
# These variables MUST be set in production
SECRET_KEY=your-super-secure-production-secret-key
DJANGO_ENV=production
DEBUG=False
ALLOWED_HOSTS=yourdomain.com,www.yourdomain.com
CSRF_TRUSTED_ORIGINS=https://yourdomain.com,https://www.yourdomain.com
```

### **Sensitive Variables**
Never commit these to version control:
- `SECRET_KEY`
- `EMAIL_HOST_PASSWORD`
- `AWS_SECRET_ACCESS_KEY`
- `DB_PASSWORD`
- `REDIS_PASSWORD`

### **Environment File Security**
```bash
# Add to .gitignore
.env
.env.local
.env.production
.env.staging

# Keep example file in version control
env.example
```

---

## 🔍 **Troubleshooting**

### **Common Issues**

#### **Variable Not Found:**
```bash
# Check if variable is set
echo $VARIABLE_NAME

# Check .env file
cat .env | grep VARIABLE_NAME

# Check Django settings
docker-compose exec web python manage.py shell -c "
from django.conf import settings
print(getattr(settings, 'VARIABLE_NAME', 'Not set'))
"
```

#### **Database Connection Issues:**
```bash
# Test database connection
docker-compose exec web python manage.py dbshell

# Check database URL
echo $DATABASE_URL

# Test connection manually
docker-compose exec web python manage.py shell -c "
from django.db import connection
cursor = connection.cursor()
cursor.execute('SELECT 1;')
print('Database connection successful')
"
```

#### **Email Configuration Issues:**
```bash
# Test email configuration
docker-compose exec web python manage.py shell -c "
from django.core.mail import send_mail
try:
    send_mail('Test', 'Test message', 'from@example.com', ['to@example.com'])
    print('Email sent successfully')
except Exception as e:
    print('Email error:', e)
"
```

### **Validation Script**
```bash
#!/bin/bash
# validate_env.sh

echo "Validating environment variables..."

# Check required variables
required_vars=("DJANGO_ENV" "SECRET_KEY" "DATABASE_URL" "REDIS_URL")

for var in "${required_vars[@]}"; do
    if [ -z "${!var}" ]; then
        echo "❌ Missing required variable: $var"
        exit 1
    else
        echo "✅ $var is set"
    fi
done

echo "✅ All required variables are set"
```

---

## 📚 **Reference Examples**

### **Complete Development Environment**
```bash
# .env.development
DJANGO_ENV=dev
SECRET_KEY=django-insecure-dev-secret-key-change-in-production
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1

# Database
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/seim_dev

# Redis
REDIS_URL=redis://localhost:6379/0

# Email (console backend for development)
EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend
DEFAULT_FROM_EMAIL=noreply@seim.local

# Celery (synchronous for development)
CELERY_TASK_ALWAYS_EAGER=True
CELERY_TASK_EAGER_PROPAGATES=True

# Logging
LOG_LEVEL=DEBUG
LOG_FILE=logs/seim_dev.log

# Static/Media
STATIC_URL=/static/
STATIC_ROOT=staticfiles/
MEDIA_URL=/media/
MEDIA_ROOT=media/
```

### **Complete Production Environment**
```bash
# .env.production
DJANGO_ENV=production
SECRET_KEY=your-super-secure-production-secret-key-generated-securely
DEBUG=False
ALLOWED_HOSTS=yourdomain.com,www.yourdomain.com
CSRF_TRUSTED_ORIGINS=https://yourdomain.com,https://www.yourdomain.com

# Database
DATABASE_URL=postgresql://seim_user:secure_password@db:5432/seim_prod

# Redis
REDIS_URL=redis://redis:6379/0

# Email (SMTP)
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=your-email@gmail.com
EMAIL_HOST_PASSWORD=your-app-password
DEFAULT_FROM_EMAIL=noreply@yourdomain.com

# Celery (asynchronous)
CELERY_BROKER_URL=redis://redis:6379/0
CELERY_RESULT_BACKEND=redis://redis:6379/0

# Security
SECURE_SSL_REDIRECT=True
SESSION_COOKIE_SECURE=True
CSRF_COOKIE_SECURE=True
SECURE_BROWSER_XSS_FILTER=True
SECURE_CONTENT_TYPE_NOSNIFF=True
X_FRAME_OPTIONS=DENY

# AWS S3 (optional)
AWS_ACCESS_KEY_ID=your-aws-access-key
AWS_SECRET_ACCESS_KEY=your-aws-secret-key
AWS_STORAGE_BUCKET_NAME=seim-media-bucket
AWS_S3_REGION_NAME=us-east-1

# Logging
LOG_LEVEL=WARNING
SENTRY_DSN=https://your-sentry-dsn@sentry.io/project-id

# Static/Media (with CDN)
STATIC_URL=https://cdn.yourdomain.com/static/
STATIC_ROOT=staticfiles/
MEDIA_URL=https://cdn.yourdomain.com/media/
MEDIA_ROOT=media/
```

---

### **CI secrets (GitHub Actions, not `.env`)**

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `CODECOV_TOKEN` | Maintainers on `mariomanza150/SEIM` | (unset) | Codecov upload token. Set as a **GitHub Actions secret** only. Coverage XML/LCOV is always generated. Upload runs when the secret is present; a missing secret warns and skips upload (CI stays green). See [`.github/README.md`](../.github/README.md). |

Do not put `CODECOV_TOKEN` in `.env` or `env.example`.

---

## 🧪 **Tester toolkit (qa app)**

| Variable | Default | Description |
|----------|---------|-------------|
| `TESTER_TOOLS_ENABLED` | `false` | Master switch for the tester toolkit (Report issue widget, demo role switcher, impersonation, outbox). |
| `DEPLOY_TIER` | `development` (`production` under `seim.settings.production`) | Tools only run when this is `development` or `test`. The local-prod test stack sets `test`. System check `qa.E001` refuses to start when tools are on with any other tier. |
| `TESTER_DEMO_PASSWORD` | (unset) | Shared password for accounts created by `manage.py seed_test_accounts`. Lives only in the server env file; never shown in the UI or committed. |
| `QA_MAX_ATTACHMENTS` | `5` | Files per QA report. |
| `QA_MAX_IMAGE_MB` / `QA_MAX_VIDEO_MB` | `10` / `25` | Size limits for screenshots/logs and screen recordings. |
| `EMAIL_BACKEND=qa.mail.CaptureEmailBackend` | — | Test servers: store outgoing email in the database (tester **Email outbox**) instead of delivering it. Refuses to load on `DEPLOY_TIER=production` (system check `qa.E002`). Captured mail is pruned after 14 days. |
| `GIT_COMMIT` | (unset) | Build commit (set by `scripts/deploy-local-prod.ps1` as a Docker build arg); shown in the tester version badge. |

Testers are designated in Django admin (**Users → "Is tester"**). See `docs/tester_guide.md`.

---

## 🔗 **Related Documentation**

- [Installation Guide](installation.md)
- [Deployment Guide](deployment.md)
- [Troubleshooting Guide](troubleshooting.md)
- [Admin Guide](admin_guide.md)
- [White-labeling](white_labeling.md)

---

**Last Updated**: December 2024
**Version**: 1.0

---

## Error reporting and log capture (GlitchTip)

Backend (runtime, `.env.local-prod`):

| Variable | Default | Purpose |
|---|---|---|
| `SENTRY_DSN` | empty (off) | Backend GlitchTip project DSN (`seim`) |
| `SENTRY_ENVIRONMENT` | `DJANGO_ENV` | Environment tag |
| `SENTRY_RELEASE` | deployed git SHA | Release tag (`GIT_COMMIT` baked into the image by the deploy script; `-SkipBuild` keeps it) |
| `SENTRY_SAMPLE_RATE` / `SENTRY_TRACES_SAMPLE_RATE` | `1.0` / `0.05` | Error and trace sampling |
| `SENTRY_LOGS_LEVEL` | `WARNING` | Python log records at this level and up are sent as structured logs; `off` disables |

Frontend (build time, passed as Docker build args from the same env file):

| Variable | Default | Purpose |
|---|---|---|
| `VITE_SENTRY_DSN` | empty (off) | Frontend GlitchTip project DSN (`seim-web`) on the public ingest host (only `/api/<id>/envelope|store` exposed) |
| `VITE_SENTRY_ENVIRONMENT` | `SENTRY_ENVIRONMENT` | Environment tag |
| `VITE_SENTRY_SAMPLE_RATE` / `VITE_SENTRY_TRACES_SAMPLE_RATE` | `1.0` / `0.05` | Sampling |
| `VITE_SENTRY_LOGS_LEVEL` | `warn` | Console levels sent as logs (`off` disables); breadcrumbs are capped at 50 |

Privacy: `send_default_pii`/`sendDefaultPii` are off on both sides; request bodies, cookies, auth headers, tokens,
names and e-mail addresses are removed from errors, breadcrumbs and logs (`before_send` / `before_send_log`).
Never commit a real DSN; it belongs only in the server's gitignored env file.

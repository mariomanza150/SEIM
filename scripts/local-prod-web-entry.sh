#!/usr/bin/env bash
# Entry for docker-compose.local-prod.yml web service: wait for Postgres, collect
# static files, then gunicorn.
# Migrations run via the one-shot ``migrate`` Compose service (deploy script) before
# rollout.
#
# Order is intentional and must stay this way:
#   1) wait for DB
#   2) collectstatic --noinput  (must finish before the app server)
#   3) exec gunicorn
# WhiteNoise (DEBUG=False, WHITENOISE_AUTOREFRESH unset/off) indexes STATIC_ROOT once
# when each worker starts. A post-start or background collectstatic would leave
# /static/assets/* 404 until restart. Do not enable autorefresh in prod.
# Celery worker/beat use different commands and do not run this script.
set -eu

echo "Waiting for database (DNS + TCP)..."
python /app/scripts/wait_for_db_tcp.py

echo "Collecting static files into STATIC_ROOT..."
python manage.py collectstatic --noinput

echo "Starting Gunicorn..."
exec gunicorn seim.wsgi:application --bind 0.0.0.0:8000 --workers 2 --worker-class sync --timeout 30 --access-logfile - --error-logfile - --log-level info

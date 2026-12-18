#!/bin/bash
# Wait until the Celery/Redis broker answers PING (Compose stack restarts).
set -eu

echo "Waiting for Redis to be ready..."

if [ -z "${CELERY_BROKER_URL:-${REDIS_URL:-}}" ]; then
  echo "ERROR: CELERY_BROKER_URL or REDIS_URL must be set"
  exit 1
fi

check_redis() {
  python - <<'PY'
import os
import sys

import redis

url = os.environ.get("CELERY_BROKER_URL") or os.environ.get("REDIS_URL") or ""
if not url:
    sys.exit(1)

client = redis.from_url(url, socket_connect_timeout=2, socket_timeout=2)
try:
    sys.exit(0 if client.ping() else 1)
except redis.RedisError:
    sys.exit(1)
PY
}

timeout=60
counter=0
while ! check_redis && [ "$counter" -lt "$timeout" ]; do
  echo "Redis not ready yet... waiting ($counter/$timeout)"
  sleep 2
  counter=$((counter + 2))
done

if [ "$counter" -ge "$timeout" ]; then
  echo "ERROR: Redis connection timeout after ${timeout} seconds"
  exit 1
fi

echo "Redis is ready!"

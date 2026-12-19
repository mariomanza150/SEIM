"""Settings and Compose contracts for Redis/DB connection resilience."""

from __future__ import annotations

import ast
import re
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

REPO_ROOT = Path(__file__).resolve().parents[3]

COMPOSE_FILES = (
    REPO_ROOT / "docker-compose.yml",
    REPO_ROOT / "docker-compose.prod.yml",
    REPO_ROOT / "docker-compose.local-prod.yml",
    REPO_ROOT / "docker-compose.lean.yml",
    REPO_ROOT / "docker-compose.e2e.yml",
)


class TestCeleryBrokerRetrySettings(SimpleTestCase):
    def test_broker_retries_enabled_on_startup(self):
        self.assertTrue(settings.CELERY_BROKER_CONNECTION_RETRY)
        self.assertTrue(settings.CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP)
        self.assertGreaterEqual(settings.CELERY_BROKER_CONNECTION_MAX_RETRIES, 1)
        self.assertGreater(settings.CELERY_BROKER_CONNECTION_TIMEOUT, 0)
        transport = settings.CELERY_BROKER_TRANSPORT_OPTIONS
        self.assertTrue(transport.get("retry_on_timeout"))
        self.assertGreaterEqual(transport.get("socket_connect_timeout", 0), 1)


class TestProductionDatabaseHealthChecks(SimpleTestCase):
    def test_production_enables_conn_health_checks(self):
        source = (REPO_ROOT / "seim" / "settings" / "production.py").read_text(
            encoding="utf-8"
        )
        ast.parse(source)
        self.assertIn('["CONN_HEALTH_CHECKS"]', source)
        self.assertRegex(
            source,
            re.compile(r'CONN_HEALTH_CHECKS".*default=True', re.DOTALL),
        )
        self.assertRegex(
            source,
            re.compile(r'CONN_MAX_AGE".*default=60'),
        )

    def test_production_enables_libpq_tcp_keepalives(self):
        source = (REPO_ROOT / "seim" / "settings" / "production.py").read_text(
            encoding="utf-8"
        )
        self.assertIn('setdefault("keepalives", 1)', source)
        self.assertRegex(
            source,
            re.compile(r'keepalives_idle".*default=30', re.DOTALL),
        )
        self.assertRegex(
            source,
            re.compile(r'keepalives_interval".*default=10', re.DOTALL),
        )
        self.assertRegex(
            source,
            re.compile(r'keepalives_count".*default=5', re.DOTALL),
        )
        env_example = (REPO_ROOT / "env.example").read_text(encoding="utf-8")
        self.assertIn("CONN_HEALTH_CHECKS=true", env_example)
        self.assertIn("DB_KEEPALIVES_IDLE", env_example)


class TestComposeHealthDependsOn(SimpleTestCase):
    def test_compose_files_use_pg_and_redis_healthchecks(self):
        for path in COMPOSE_FILES:
            text = path.read_text(encoding="utf-8")
            self.assertIn("pg_isready", text, path.name)
            self.assertIn("redis-cli", text, path.name)
            self.assertIn("condition: service_healthy", text, path.name)

    def test_worker_and_beat_wait_for_redis(self):
        for name in (
            "docker-compose.yml",
            "docker-compose.prod.yml",
            "docker-compose.local-prod.yml",
            "docker-compose.lean.yml",
        ):
            text = (REPO_ROOT / name).read_text(encoding="utf-8")
            self.assertIn("wait-for-redis.sh", text, name)
            self.assertIn("condition: service_healthy", text, name)

    def test_prod_redis_healthcheck_authenticates(self):
        text = (REPO_ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8")
        self.assertIn("$$REDIS_PASSWORD", text)
        self.assertIn("redis-cli -a", text)
        self.assertIn("ping | grep -q PONG", text)
        self.assertNotIn('["CMD", "redis-cli", "--raw", "incr", "ping"]', text)

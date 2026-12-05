"""Contract checks for production-ish Compose stability defaults."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

COMPOSE_FILES = (
    ROOT / "docker-compose.local-prod.yml",
    ROOT / "docker-compose.lean.yml",
    ROOT / "docker-compose.prod.yml",
)


def test_compose_pins_postgres_redis_patch_tags():
    for path in COMPOSE_FILES:
        text = path.read_text(encoding="utf-8")
        assert "postgres:15.20-alpine" in text, path.name
        assert "redis:7.2.17-alpine" in text, path.name
        assert "postgres:15-alpine\n" not in text, path.name
        assert "redis:7.2-alpine\n" not in text, path.name


def test_compose_has_log_rotation_and_restart_policy():
    for path in COMPOSE_FILES:
        text = path.read_text(encoding="utf-8")
        assert "x-logging:" in text, path.name
        assert 'max-size: "10m"' in text, path.name
        assert 'max-file: "3"' in text, path.name
        assert "restart: unless-stopped" in text, path.name
        assert "logging: *default-logging" in text, path.name


def test_compose_uses_service_healthy_depends_on():
    for path in COMPOSE_FILES:
        text = path.read_text(encoding="utf-8")
        assert "condition: service_healthy" in text, path.name


def test_prod_and_local_prod_have_compose_native_mem_limits():
    for name in ("docker-compose.local-prod.yml", "docker-compose.prod.yml"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "mem_limit:" in text
        # Steady-state defaults should stay inside the shared-host ~3–4 GiB envelope.
        assert (
            "WEB_MEM_LIMIT:-768m" in text
            or "WEB_MEM_LIMIT:-768M" in text
            or ("mem_limit: ${WEB_MEM_LIMIT:-768m}" in text)
        )


def test_prod_nginx_waits_for_healthy_web():
    text = (ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8")
    assert "nginx:1.25.5-alpine" in text
    assert "condition: service_healthy" in text
    # web healthcheck present
    assert "/health/live/" in text


def test_clamav_profile_untouched_as_optional():
    text = (ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8")
    assert "profiles:" in text
    assert "clamav" in text
    assert "clamav/clamav:1.0-alpine" in text

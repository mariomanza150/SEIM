"""Compose healthchecks and memory/resource limits for app/db/cache services."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]

COMPOSE_FILES = (
    ROOT / "docker-compose.prod.yml",
    ROOT / "docker-compose.lean.yml",
    ROOT / "docker-compose.local-prod.yml",
)

# Logical roles → possible service names across compose variants.
ROLE_SERVICES = {
    "app": ("web",),
    "db": ("db", "postgres"),
    "cache": ("redis",),
}


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _service(compose: dict, names: tuple[str, ...]) -> tuple[str, dict]:
    services = compose.get("services") or {}
    for name in names:
        if name in services and isinstance(services[name], dict):
            return name, services[name]
    raise AssertionError(f"none of {names} found in services")


def _has_mem_limit(svc: dict) -> bool:
    if svc.get("mem_limit"):
        return True
    deploy = svc.get("deploy") or {}
    resources = deploy.get("resources") or {}
    limits = resources.get("limits") or {}
    return bool(limits.get("memory"))


@pytest.mark.parametrize("path", COMPOSE_FILES, ids=lambda p: p.name)
@pytest.mark.parametrize("role", sorted(ROLE_SERVICES))
def test_core_services_have_healthchecks(path: Path, role: str):
    compose = _load(path)
    name, svc = _service(compose, ROLE_SERVICES[role])
    health = svc.get("healthcheck")
    assert isinstance(health, dict) and health.get("test"), (
        f"{path.name} service {name} ({role}) missing healthcheck.test"
    )


@pytest.mark.parametrize("path", COMPOSE_FILES, ids=lambda p: p.name)
@pytest.mark.parametrize("role", sorted(ROLE_SERVICES))
def test_core_services_have_memory_limits(path: Path, role: str):
    compose = _load(path)
    name, svc = _service(compose, ROLE_SERVICES[role])
    assert _has_mem_limit(svc), (
        f"{path.name} service {name} ({role}) missing mem_limit / deploy.resources.limits.memory"
    )


@pytest.mark.parametrize(
    "path",
    (ROOT / "docker-compose.prod.yml", ROOT / "docker-compose.local-prod.yml"),
    ids=lambda p: p.name,
)
def test_web_depends_on_healthy_db_and_redis(path: Path):
    compose = _load(path)
    web = (compose.get("services") or {}).get("web") or {}
    depends = web.get("depends_on") or {}
    # Compose v2 long form
    if isinstance(depends, dict):
        for dep in ("db", "redis"):
            if dep in depends:
                assert depends[dep].get("condition") == "service_healthy", path.name
    else:
        pytest.fail(f"{path.name} web.depends_on should use service_healthy long form")


def test_local_prod_web_healthcheck_hits_live_endpoint():
    text = (ROOT / "docker-compose.local-prod.yml").read_text(encoding="utf-8")
    assert "/health/live/" in text

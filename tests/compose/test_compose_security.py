"""Production Compose security contracts (pins, passwords, published ports)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]

# Hardened / production-ish stacks (not the local-prod convenience defaults).
PROD_COMPOSE_FILES = (
    ROOT / "docker-compose.prod.yml",
    ROOT / "docker-compose.lean.yml",
)

# All deployable stacks checked for image pins and accidental :latest.
ALL_COMPOSE_FILES = PROD_COMPOSE_FILES + (ROOT / "docker-compose.local-prod.yml",)

# Admin / data plane ports that must not be published on all interfaces in prod.
_SENSITIVE_HOST_PORTS = frozenset({"5432", "6379", "5555", "15672", "9200", "5601"})

_WEAK_PASSWORD_PATTERNS = (
    re.compile(
        r"(?i)password['\"]?\s*[:=]\s*['\"]?(password|pass|admin|root|changeme|secret|123456)\b"
    ),
    re.compile(r"(?i)POSTGRES_PASSWORD:\s*(password|changeme123|seimpass|postgres)\b"),
    re.compile(r"(?i)REDIS_PASSWORD:\s*(password|redis123|changeme)\b"),
    re.compile(r"(?i)SECRET_KEY:\s*(changeme|secret|your-secret)\b"),
)


def _load_compose(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _iter_images(compose: dict):
    for name, svc in (compose.get("services") or {}).items():
        if not isinstance(svc, dict):
            continue
        image = svc.get("image")
        if image:
            yield name, str(image)


def _published_host_ports(service: dict) -> list[str]:
    """Return host-side port numbers from a Compose ``ports`` list."""
    ports = service.get("ports") or []
    host_ports: list[str] = []
    for entry in ports:
        if isinstance(entry, int):
            host_ports.append(str(entry))
            continue
        if not isinstance(entry, str):
            continue
        # Forms: "80:80", "127.0.0.1:5432:5432", "8020:8000", "0.0.0.0:5432:5432"
        parts = entry.split(":")
        if len(parts) == 1:
            host_ports.append(parts[0].split("/")[0])
        elif len(parts) == 2:
            host_ports.append(parts[0].split("/")[0])
        elif len(parts) >= 3:
            host_ports.append(parts[1].split("/")[0])
    return host_ports


def _binds_all_interfaces(port_entry: str) -> bool:
    """True when the publish binds 0.0.0.0 / bare host port (not 127.0.0.1)."""
    if not isinstance(port_entry, str):
        return True
    parts = port_entry.split(":")
    if len(parts) >= 3:
        host = parts[0]
        return host in ("0.0.0.0", "", "*")
    # "5432:5432" publishes on all interfaces
    return True


@pytest.mark.parametrize("path", ALL_COMPOSE_FILES, ids=lambda p: p.name)
def test_no_latest_image_tags(path: Path):
    compose = _load_compose(path)
    for svc_name, image in _iter_images(compose):
        assert not image.endswith(":latest"), (
            f"{path.name} service {svc_name} uses :latest ({image})"
        )
        assert ":latest@" not in image, (
            f"{path.name} service {svc_name} uses :latest digest pin ({image})"
        )


@pytest.mark.parametrize("path", PROD_COMPOSE_FILES, ids=lambda p: p.name)
def test_prod_compose_rejects_weak_default_passwords(path: Path):
    text = path.read_text(encoding="utf-8")
    for pattern in _WEAK_PASSWORD_PATTERNS:
        match = pattern.search(text)
        assert match is None, (
            f"{path.name} contains weak/default password: {match.group(0)!r}"
        )

    # Prod/lean must require env interpolation for secrets (no bare literals).
    assert "REDIS_PASSWORD" in text
    assert re.search(r"\$\{REDIS_PASSWORD[^}]*\}", text), path.name
    if path.name == "docker-compose.prod.yml":
        assert "POSTGRES_PASSWORD_FILE" in text or re.search(
            r"\$\{POSTGRES_PASSWORD[^}]*\}", text
        )
    if path.name == "docker-compose.lean.yml":
        assert "${POSTGRES_PASSWORD:?Set POSTGRES_PASSWORD" in text
        assert "${REDIS_PASSWORD:?Set REDIS_PASSWORD" in text


@pytest.mark.parametrize("path", PROD_COMPOSE_FILES, ids=lambda p: p.name)
def test_prod_no_unintended_admin_port_publishes(path: Path):
    compose = _load_compose(path)
    for svc_name, svc in (compose.get("services") or {}).items():
        if not isinstance(svc, dict):
            continue
        for entry in svc.get("ports") or []:
            entry_s = str(entry)
            host_ports = _published_host_ports({"ports": [entry]})
            for hp in host_ports:
                if hp in _SENSITIVE_HOST_PORTS and _binds_all_interfaces(entry_s):
                    pytest.fail(
                        f"{path.name} service {svc_name} publishes sensitive port "
                        f"{hp} on all interfaces ({entry_s})"
                    )


def test_clamav_remains_optional_profile_on_prod():
    """WIN-A8 / shared-host prod keeps ClamAV OFF unless explicitly profiled."""
    text = (ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8")
    assert "profiles:" in text
    assert "- clamav" in text or "clamav" in text
    # Not started by default: profile-gated.
    compose = _load_compose(ROOT / "docker-compose.prod.yml")
    clamav = (compose.get("services") or {}).get("clamav") or {}
    assert "clamav" in (clamav.get("profiles") or [])

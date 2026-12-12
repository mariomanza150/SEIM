"""Contract checks for local-prod web entrypoint static collection order."""

from __future__ import annotations

import re
from pathlib import Path

from django.core.management import call_command

ROOT = Path(__file__).resolve().parents[3]
ENTRYPOINT = ROOT / "scripts" / "local-prod-web-entry.sh"


def _entrypoint_body() -> str:
    return ENTRYPOINT.read_text(encoding="utf-8")


def test_local_prod_web_entry_exists_and_fails_loud():
    assert ENTRYPOINT.is_file()
    text = _entrypoint_body()
    assert text.startswith("#!/usr/bin/env bash")
    assert "set -eu" in text or re.search(r"^set -e\b", text, re.M)


def test_local_prod_web_entry_runs_collectstatic_before_gunicorn():
    """WhiteNoise indexes STATIC_ROOT once at worker start; collectstatic must finish first."""
    text = _entrypoint_body()
    # Executable lines only (ignore comments that may mention either command).
    code_lines = [
        line
        for line in text.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    code = "\n".join(code_lines)

    assert "collectstatic" in code
    assert "--noinput" in code
    assert "gunicorn" in code

    collect_idx = code.index("collectstatic")
    gunicorn_idx = code.index("gunicorn")
    assert collect_idx < gunicorn_idx, (
        "collectstatic must run before gunicorn so WhiteNoise sees populated STATIC_ROOT"
    )

    # Fail loud: collectstatic is foreground and must abort the entrypoint on error.
    collect_line = next(line for line in code_lines if "collectstatic" in line)
    assert not collect_line.rstrip().endswith("&")


def test_local_prod_web_entry_does_not_enable_whitenoise_autorefresh():
    # Comments may mention autorefresh; only executable lines must stay clean.
    code = "\n".join(
        line
        for line in _entrypoint_body().splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ).lower()
    assert "whitenoise_autorefresh" not in code
    assert "autorefresh=1" not in code
    assert "autorefresh=true" not in code


def test_production_settings_leave_whitenoise_autorefresh_off(settings):
    # Prod must keep the WhiteNoise default (off when DEBUG is False).
    prod_text = (ROOT / "seim" / "settings" / "production.py").read_text(
        encoding="utf-8"
    )
    base_text = (ROOT / "seim" / "settings" / "base.py").read_text(encoding="utf-8")
    assert "WHITENOISE_AUTOREFRESH" not in prod_text
    assert "WHITENOISE_AUTOREFRESH" not in base_text
    assert not getattr(settings, "WHITENOISE_AUTOREFRESH", False)


def test_collectstatic_copies_login_page_vue_assets(tmp_path, settings):
    """Login SPA JS/CSS under frontend-vue/dist/assets must land in STATIC_ROOT."""
    dist = tmp_path / "frontend-vue" / "dist"
    assets = dist / "assets"
    assets.mkdir(parents=True)
    (assets / "index-testhash.js").write_text("console.log('seim');", encoding="utf-8")
    (dist / "index.html").write_text(
        '<script type="module" src="/static/assets/index-testhash.js"></script>',
        encoding="utf-8",
    )

    static_root = tmp_path / "staticfiles"
    static_root.mkdir()

    # Same shape as seim.settings.base: include dist (not dist/assets) so paths keep assets/.
    dirs = [Path(p) for p in settings.STATICFILES_DIRS if "frontend-vue" not in str(p)]
    dirs.append(dist)
    settings.STATICFILES_DIRS = dirs
    settings.STATIC_ROOT = static_root
    # Avoid Manifest storage needing a full project static tree in this stub.
    settings.STORAGES = {
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
        },
    }
    settings.STATICFILES_STORAGE = (
        "django.contrib.staticfiles.storage.StaticFilesStorage"
    )

    call_command("collectstatic", interactive=False, verbosity=0)

    collected = static_root / "assets" / "index-testhash.js"
    assert collected.is_file(), f"expected login JS under {collected}"
    assert "seim" in collected.read_text(encoding="utf-8")

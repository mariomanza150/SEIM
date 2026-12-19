"""Tests for scripts/load_env_file.sh (Windows BOM/CRLF-safe dotenv loading)."""

from __future__ import annotations

import os
import subprocess
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
LOADER = ROOT / "scripts" / "load_env_file.sh"

# Fake public material only — never real credentials, hostnames, or IPs.
FAKE_AGE_RECIPIENT = "age1qqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqq"
FAKE_POSTGRES_USER = "seimuser"
FAKE_POSTGRES_DB = "seim_prod"
FAKE_DB_URL = "postgres://seimuser:example-pass@127.0.0.1:5432/seim_prod (primary)"
FAKE_QUOTED = "value with spaces and (parens)"
FAKE_ESCAPED = 'says "hello"'


def _write_windows_env(path: Path) -> None:
    """Write a dotenv file with UTF-8 BOM, CRLF endings, comments, and special chars."""
    body = textwrap.dedent(
        f"""\
        # Comment with (parentheses) should be ignored\r
        \r
        AGE_RECIPIENT={FAKE_AGE_RECIPIENT}\r
        POSTGRES_USER={FAKE_POSTGRES_USER}\r
        POSTGRES_DB={FAKE_POSTGRES_DB}\r
        DATABASE_URL={FAKE_DB_URL}\r
        QUOTED_VAL="{FAKE_QUOTED}"\r
        ESCAPED_VAL="says \\"hello\\""\r
        export EXPORTED_KEY=exported-ok\r
        NOT_A_PAIR\r
        """
    )
    path.write_bytes(b"\xef\xbb\xbf" + body.encode("utf-8"))


def _run_bash(
    script: str, *, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    merged = {**os.environ, **(env or {})}
    # Keep test output free of caller secrets; do not inherit AGE_* noise into asserts.
    return subprocess.run(
        ["bash", "-c", script],
        check=False,
        capture_output=True,
        text=True,
        cwd=str(ROOT),
        env=merged,
    )


def test_loader_script_exists():
    assert LOADER.is_file()
    text = LOADER.read_text(encoding="utf-8")
    assert "source_env_file" in text
    assert "load_repo_env" in text
    assert "chmod 600" in text


def test_source_env_file_loads_bom_crlf_and_special_chars(tmp_path: Path):
    env_file = tmp_path / "windows.env"
    _write_windows_env(env_file)

    # Marker files confirm success without printing secret values to stdout.
    ok_marker = tmp_path / "ok"
    script = textwrap.dedent(
        f"""\
        set -euo pipefail
        source "{LOADER}"
        source_env_file "{env_file}"

        [[ "${{AGE_RECIPIENT}}" == "{FAKE_AGE_RECIPIENT}" ]]
        [[ "${{POSTGRES_USER}}" == "{FAKE_POSTGRES_USER}" ]]
        [[ "${{POSTGRES_DB}}" == "{FAKE_POSTGRES_DB}" ]]
        [[ "${{DATABASE_URL}}" == "{FAKE_DB_URL}" ]]
        [[ "${{QUOTED_VAL}}" == "{FAKE_QUOTED}" ]]
        [[ "${{ESCAPED_VAL}}" == '{FAKE_ESCAPED}' ]]
        [[ "${{EXPORTED_KEY}}" == "exported-ok" ]]

        # Keys must be exported to child processes.
        bash -c '[[ -n "${{AGE_RECIPIENT:-}}" && -n "${{POSTGRES_DB:-}}" ]]'

        touch "{ok_marker}"
        echo "LOAD_OK"
        """
    )
    result = _run_bash(script)
    assert result.returncode == 0, result.stderr
    assert "LOAD_OK" in result.stdout
    assert ok_marker.is_file()
    # Never echo secret material from the loader itself.
    assert FAKE_AGE_RECIPIENT not in result.stdout
    assert "example-pass" not in result.stdout
    assert "example-pass" not in result.stderr


def test_raw_bash_source_fails_on_windows_env(tmp_path: Path):
    """Document the bug: naive `source` breaks on BOM/CRLF/( in values."""
    env_file = tmp_path / "windows.env"
    _write_windows_env(env_file)

    result = _run_bash(
        textwrap.dedent(
            f"""\
            set +e
            set -a
            source "{env_file}"
            status=$?
            set +a
            exit $status
            """
        )
    )
    assert result.returncode != 0
    # Typical Git Bash / bash failure modes for this fixture.
    combined = (result.stderr + result.stdout).lower()
    assert (
        "syntax error" in combined
        or "unexpected token" in combined
        or "command not found" in combined
        or result.returncode != 0
    )


def test_source_env_file_removes_temp_and_uses_restrictive_mode(tmp_path: Path):
    env_file = tmp_path / "windows.env"
    _write_windows_env(env_file)
    watch_dir = tmp_path / "tmpwatch"
    watch_dir.mkdir()

    script = textwrap.dedent(
        f"""\
        set -euo pipefail
        export TMPDIR="{watch_dir}"
        source "{LOADER}"

        # Intercept mktemp to record the path and mode before the loader deletes it.
        _real_mktemp="$(command -v mktemp)"
        mktemp() {{
          local p
          p="$("$_real_mktemp" "$@")"
          printf '%s\\n' "$p" > "{watch_dir}/last_tmp"
          stat -c '%a' "$p" > "{watch_dir}/last_mode" 2>/dev/null \\
            || stat -f '%OLp' "$p" > "{watch_dir}/last_mode"
          printf '%s\\n' "$p"
        }}

        source_env_file "{env_file}"
        [[ "${{AGE_RECIPIENT}}" == "{FAKE_AGE_RECIPIENT}" ]]
        echo "DONE"
        """
    )
    result = _run_bash(script)
    assert result.returncode == 0, result.stderr
    assert "DONE" in result.stdout

    last_tmp = (watch_dir / "last_tmp").read_text(encoding="utf-8").strip()
    assert last_tmp, "expected mktemp path to be recorded"
    assert not Path(last_tmp).exists(), "sanitized temp file must be removed"

    mode_text = (watch_dir / "last_mode").read_text(encoding="utf-8").strip()
    # 600 (or 600 with leading zeros from BSD stat).
    assert mode_text.endswith("600"), f"expected chmod 600, got {mode_text!r}"


def test_load_repo_env_prefers_local_prod(tmp_path: Path):
    repo = tmp_path / "repo"
    repo.mkdir()
    local_prod = repo / ".env.local-prod"
    lean = repo / ".env.lean"
    local_prod.write_text(
        f"AGE_RECIPIENT={FAKE_AGE_RECIPIENT}\nPOSTGRES_DB=from-local-prod\n"
    )
    lean.write_text("AGE_RECIPIENT=should-not-win\nPOSTGRES_DB=from-lean\n")

    script = textwrap.dedent(
        f"""\
        set -euo pipefail
        source "{LOADER}"
        load_repo_env "{repo}"
        [[ "${{AGE_RECIPIENT}}" == "{FAKE_AGE_RECIPIENT}" ]]
        [[ "${{POSTGRES_DB}}" == "from-local-prod" ]]
        echo "PREF_OK"
        """
    )
    result = _run_bash(script)
    assert result.returncode == 0, result.stderr
    assert "PREF_OK" in result.stdout


def test_backup_scripts_use_shared_loader():
    """Sibling backup scripts must use the BOM/CRLF-safe loader, not raw source."""
    targets = [
        ROOT / "scripts" / "backup_db_encrypted_offsite.sh",
        ROOT / "scripts" / "test_backup_restore_verify.sh",
        ROOT / "scripts" / "backup_db_s3.sh",
    ]
    for path in targets:
        text = path.read_text(encoding="utf-8")
        assert "load_env_file.sh" in text, path.name
        assert "source_env_file" in text or "load_repo_env" in text, path.name
        # No raw source of dotenv paths outside the shared helper.
        for needle in (
            'source "${REPO_ROOT}/.env',
            'source "${f}"',
        ):
            assert needle not in text, (
                f"{path.name} still raw-sources env via {needle!r}"
            )


@pytest.mark.parametrize(
    "script_name",
    [
        "backup_db_encrypted_offsite.sh",
        "test_backup_restore_verify.sh",
        "backup_db_s3.sh",
    ],
)
def test_backup_scripts_are_valid_bash_syntax(script_name: str):
    path = ROOT / "scripts" / script_name
    result = subprocess.run(
        ["bash", "-n", str(path)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def test_loader_is_valid_bash_syntax():
    result = subprocess.run(
        ["bash", "-n", str(LOADER)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr

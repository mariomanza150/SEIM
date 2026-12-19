"""Guard against pg_restore --list being given '-' as a filename.

PostgreSQL 15+ treats a bare '-' argument as a path, so
``pg_restore --list - < dump`` fails with ``could not open input file "-"``.
Stdin works only when no filename argument is passed:
``pg_restore --list < dump``.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_DIR = ROOT / "scripts"

# Matches ``--list -`` as a standalone filename arg (space after dash),
# not options like ``--list -U``.
_PG_RESTORE_LIST_DASH_FILENAME = re.compile(r"pg_restore\b[^\n]*\b--list\s+-\s")


def test_no_shell_script_passes_dash_filename_to_pg_restore_list():
    offenders: list[str] = []
    for path in sorted(SCRIPTS_DIR.glob("*.sh")):
        text = path.read_text(encoding="utf-8")
        if _PG_RESTORE_LIST_DASH_FILENAME.search(text):
            offenders.append(path.name)
    assert not offenders, (
        "pg_restore --list must not get '-' as a filename "
        f"(omit the path so TOC is read from stdin): {offenders}"
    )


def test_backup_scripts_use_pg_restore_list_stdin():
    targets = (
        "backup_db_encrypted_offsite.sh",
        "test_backup_restore_verify.sh",
    )
    for name in targets:
        text = (SCRIPTS_DIR / name).read_text(encoding="utf-8")
        assert "pg_restore --list <" in text, (
            f"{name} must verify dump TOC via stdin: pg_restore --list < ..."
        )
        assert "pg_restore --list -" not in text, (
            f"{name} must not pass '-' as a pg_restore --list filename"
        )

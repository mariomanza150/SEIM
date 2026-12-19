"""Fail CI when ES/EN Vue locale keys or interpolation placeholders drift."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
EN_PATH = ROOT / "frontend-vue" / "src" / "locales" / "en.json"
ES_PATH = ROOT / "frontend-vue" / "src" / "locales" / "es.json"

# vue-i18n named / list placeholders: {name}, {0}, {'@'} etc.
_PLACEHOLDER_RE = re.compile(r"\{([^{}]+)\}")


def _flatten(obj, prefix: str = "") -> dict[str, str]:
    flat: dict[str, str] = {}
    if isinstance(obj, dict):
        for key, value in obj.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            flat.update(_flatten(value, path))
    elif isinstance(obj, list):
        for idx, value in enumerate(obj):
            path = f"{prefix}[{idx}]"
            flat.update(_flatten(value, path))
    else:
        flat[prefix] = "" if obj is None else str(obj)
    return flat


def _placeholders(text: str) -> set[str]:
    return set(_PLACEHOLDER_RE.findall(text))


@pytest.fixture(scope="module")
def locales() -> tuple[dict[str, str], dict[str, str]]:
    en = _flatten(json.loads(EN_PATH.read_text(encoding="utf-8")))
    es = _flatten(json.loads(ES_PATH.read_text(encoding="utf-8")))
    return en, es


def test_locale_files_exist():
    assert EN_PATH.is_file()
    assert ES_PATH.is_file()


def test_es_en_keys_match(locales):
    en, es = locales
    only_en = sorted(set(en) - set(es))
    only_es = sorted(set(es) - set(en))
    assert not only_en, (
        f"Keys in en.json missing from es.json ({len(only_en)}): {only_en[:20]}"
    )
    assert not only_es, (
        f"Keys in es.json missing from en.json ({len(only_es)}): {only_es[:20]}"
    )


def test_es_en_interpolation_placeholders_match(locales):
    en, es = locales
    mismatches: list[str] = []
    for key in sorted(set(en) & set(es)):
        pe, ps = _placeholders(en[key]), _placeholders(es[key])
        if pe != ps:
            mismatches.append(f"{key}: en={sorted(pe)} es={sorted(ps)}")
    assert not mismatches, "Interpolation placeholder drift:\n" + "\n".join(
        mismatches[:30]
    )

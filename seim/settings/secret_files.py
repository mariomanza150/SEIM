"""Load Docker-style ``VAR_FILE`` secrets into the process environment.

Compose Minimum/AWS profiles mount secrets under ``/run/secrets`` and set
``SECRET_KEY_FILE`` (and similar) rather than interpolating the value into the
container env. Django/environ only read ``SECRET_KEY`` / ``EMAIL_*`` etc., so
populate those names from the file path when the value is not already set.
"""

from __future__ import annotations

import os
from collections.abc import Iterable

DEFAULT_SECRET_FILE_VARS = (
    "SECRET_KEY",
    "AWS_ACCESS_KEY_ID",
    "AWS_SECRET_ACCESS_KEY",
    "EMAIL_HOST_USER",
    "EMAIL_HOST_PASSWORD",
    "POSTGRES_PASSWORD",
    "REDIS_PASSWORD",
)


def load_secret_file_env(
    var_names: Iterable[str] = DEFAULT_SECRET_FILE_VARS,
    environ: dict[str, str] | None = None,
) -> list[str]:
    """Copy ``{NAME}_FILE`` contents into ``NAME`` when ``NAME`` is unset.

    Returns the list of variable names that were populated.
    """
    env = os.environ if environ is None else environ
    loaded: list[str] = []
    for name in var_names:
        if env.get(name):
            continue
        path = env.get(f"{name}_FILE")
        if not path:
            continue
        try:
            with open(path, encoding="utf-8") as handle:
                value = handle.read().strip()
        except OSError:
            continue
        if not value:
            continue
        env[name] = value
        loaded.append(name)
    return loaded

"""Unit tests for Docker ``*_FILE`` secret hydration."""

from pathlib import Path

from seim.settings.secret_files import load_secret_file_env


def test_load_secret_file_env_populates_missing_var(tmp_path: Path):
    secret = tmp_path / "django_secret_key"
    secret.write_text("from-file-secret\n", encoding="utf-8")
    environ = {"SECRET_KEY_FILE": str(secret)}
    loaded = load_secret_file_env(("SECRET_KEY",), environ=environ)
    assert loaded == ["SECRET_KEY"]
    assert environ["SECRET_KEY"] == "from-file-secret"


def test_load_secret_file_env_does_not_override_existing(tmp_path: Path):
    secret = tmp_path / "django_secret_key"
    secret.write_text("from-file-secret\n", encoding="utf-8")
    environ = {"SECRET_KEY": "already-set", "SECRET_KEY_FILE": str(secret)}
    loaded = load_secret_file_env(("SECRET_KEY",), environ=environ)
    assert loaded == []
    assert environ["SECRET_KEY"] == "already-set"


def test_prod_compose_sets_production_settings_and_redis_auth():
    text = Path("docker-compose.prod.yml").read_text(encoding="utf-8")
    assert "DJANGO_SETTINGS_MODULE=seim.settings.production" in text
    assert 'redis-cli -a \\"$$REDIS_PASSWORD\\" ping' in text or (
        'redis-cli -a "$$REDIS_PASSWORD" ping' in text
    )
    assert "REDIS_PASSWORD: ${REDIS_PASSWORD:?Set REDIS_PASSWORD" in text

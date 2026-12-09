"""Unit tests for db/engine.py — URL building, password source, safe rendering."""

import os

import pytest
from sqlalchemy import URL

from job_finder.config.models import DatabaseConfig
from job_finder.db.engine import (
    PASSWORD_ENV_VAR,
    MissingPasswordError,
    create_db_engine,
    database_url,
    safe_url,
)


class TestDatabaseUrl:
    """Pins where the URL parts and the password come from."""

    def test_builds_url_from_config_and_env(self) -> None:
        """Positive: config fields plus the env password make a psycopg URL."""
        os.environ[PASSWORD_ENV_VAR] = "s3cret"
        url = database_url(DatabaseConfig(host="db.local", port=6000, name="jf",
                                          user="me"))
        assert url.drivername == "postgresql+psycopg"
        assert (url.host, url.port, url.database, url.username, url.password) == (
            "db.local", 6000, "jf", "me", "s3cret",
        )

    def test_explicit_password_wins(self) -> None:
        """Positive: an explicit password is used over the env var."""
        os.environ[PASSWORD_ENV_VAR] = "from-env"
        assert database_url(DatabaseConfig(), password="given").password == "given"

    @pytest.mark.parametrize("env_value", [None, ""])
    def test_missing_password_names_the_fix(self, env_value: str | None) -> None:
        """Negative: an unset or empty password raises with the env var name."""
        if env_value is not None:
            os.environ[PASSWORD_ENV_VAR] = env_value
        with pytest.raises(MissingPasswordError, match=PASSWORD_ENV_VAR):
            database_url(DatabaseConfig())


class TestSafeUrl:
    """Pins that rendered URLs never show the password."""

    def test_hides_password(self) -> None:
        """Positive: the password is masked, the rest is kept."""
        rendered = safe_url(database_url(DatabaseConfig(), password="s3cret"))
        assert "s3cret" not in rendered
        assert "127.0.0.1:5433/job_finder" in rendered

    def test_url_without_password(self) -> None:
        """Negative: a URL without a password renders unchanged."""
        url = URL.create("postgresql+psycopg", username="u", host="h", database="d")
        assert safe_url(url) == "postgresql+psycopg://u@h/d"


class TestCreateDbEngine:
    """Pins that the engine targets the URL without connecting."""

    def test_engine_uses_url(self) -> None:
        """Positive: the engine is bound to the given URL (no connection yet)."""
        url = database_url(DatabaseConfig(), password="x")
        engine = create_db_engine(url)
        try:
            assert engine.url == url
        finally:
            engine.dispose()

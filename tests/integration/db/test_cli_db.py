"""Integration tests for the `db` CLI commands against a real Postgres database."""

import logging
import os
from pathlib import Path

import pytest
from sqlalchemy import URL

from job_finder.cli import main
from job_finder.db import main as db_main
from job_finder.db.engine import PASSWORD_ENV_VAR


def _config_for(url: URL, tmp_path: Path) -> Path:
    """Write a config pointing at ``url`` and export its password."""
    os.environ[PASSWORD_ENV_VAR] = url.password or ""
    path = tmp_path / "params.yaml"
    path.write_text(
        "database:\n"
        f"  host: {url.host}\n"
        f"  port: {url.port}\n"
        f"  name: {url.database}\n"
        f"  user: {url.username}\n",
        encoding="utf-8",
    )
    return path


class TestDbCommands:
    """Pins the db commands end to end, from config file to schema."""

    def test_migrate_then_check(self, fresh_db_url: URL, tmp_path: Path) -> None:
        """Positive: db migrate reaches head, then db check passes."""
        config = str(_config_for(fresh_db_url, tmp_path))
        assert main(["--config", config, "db", "migrate"]) == 0
        assert db_main.current_revision(fresh_db_url) == db_main.head_revision()
        assert main(["--config", config, "db", "check"]) == 0

    def test_wrong_password_exits_1(
        self, fresh_db_url: URL, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Negative: a wrong password logs the connection hint and exits 1."""
        config = str(_config_for(fresh_db_url, tmp_path))
        os.environ[PASSWORD_ENV_VAR] = "wrong-password"
        with caplog.at_level(logging.ERROR, logger="job_finder.cli"):
            assert main(["--config", config, "db", "migrate"]) == 1
        assert "JOB_FINDER_DB_PASSWORD matches secrets/.env" in caplog.text

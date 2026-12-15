"""Integration tests for the `db` CLI commands against a real Postgres database."""

import logging
import os
from pathlib import Path

import pytest
from sqlalchemy import URL

from job_finder.cli import main
from job_finder.db import migrate
from job_finder.db.engine import PASSWORD_ENV_VAR
from tests.fixtures.db import write_db_config


class TestDbCommands:
    """Pins the db commands end to end, from config file to schema."""

    def test_migrate_then_check(self, fresh_db_url: URL, tmp_path: Path) -> None:
        """Positive: db migrate reaches head, then db check passes."""
        config = str(write_db_config(fresh_db_url, tmp_path))
        assert main(["--config", config, "db", "migrate"]) == 0
        assert migrate.current_revision(fresh_db_url) == migrate.head_revision()
        assert main(["--config", config, "db", "check"]) == 0

    def test_check_before_migrate_exits_1(
        self, fresh_db_url: URL, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Negative: db check on an unmigrated database says to migrate first."""
        config = str(write_db_config(fresh_db_url, tmp_path))
        with caplog.at_level(logging.ERROR, logger="job_finder.cli"):
            assert main(["--config", config, "db", "check"]) == 1
        assert "not up to date" in caplog.text
        assert "run `python -m job_finder db migrate` first" in caplog.text

    def test_wrong_password_exits_1(
        self, fresh_db_url: URL, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Negative: a wrong password logs the connection hint and exits 1."""
        config = str(write_db_config(fresh_db_url, tmp_path))
        os.environ[PASSWORD_ENV_VAR] = "wrong-password"
        with caplog.at_level(logging.ERROR, logger="job_finder.cli"):
            assert main(["--config", config, "db", "migrate"]) == 1
        assert "JOB_FINDER_DB_PASSWORD matches secrets/.env" in caplog.text

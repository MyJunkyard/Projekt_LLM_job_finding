"""Integration tests for db/main.py and db/migrations — real Postgres round trips."""

import pytest
from sqlalchemy import URL, create_engine, text
from sqlalchemy.orm import Session

from job_finder.db import main as db_main


def _extensions(url: URL) -> set[str]:
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            return set(connection.scalars(text("SELECT extname FROM pg_extension")))
    finally:
        engine.dispose()


class TestMigrationRoundTrip:
    """Pins that every revision upgrades and downgrades cleanly."""

    def test_upgrade_reaches_head_with_pgvector(self, fresh_db_url: URL) -> None:
        """Positive: upgrade head records the head revision and enables vector."""
        assert db_main.current_revision(fresh_db_url) is None
        db_main.upgrade(fresh_db_url)
        assert db_main.current_revision(fresh_db_url) == db_main.head_revision()
        assert "vector" in _extensions(fresh_db_url)

    def test_downgrade_to_base_and_back(self, fresh_db_url: URL) -> None:
        """Positive: base removes everything, and head can be reached again."""
        db_main.upgrade(fresh_db_url)
        db_main.downgrade(fresh_db_url, "base")
        assert db_main.current_revision(fresh_db_url) is None
        assert "vector" not in _extensions(fresh_db_url)
        db_main.upgrade(fresh_db_url)
        assert db_main.current_revision(fresh_db_url) == db_main.head_revision()

    def test_models_match_migrations(self, fresh_db_url: URL) -> None:
        """Positive: at head, autogenerate finds no model changes."""
        db_main.upgrade(fresh_db_url)
        db_main.check(fresh_db_url)

    def test_check_on_unmigrated_database_fails(self, fresh_db_url: URL) -> None:
        """Negative: check refuses a database that is not at head."""
        from alembic.util.exc import CommandError

        with pytest.raises(CommandError, match="not up to date"):
            db_main.check(fresh_db_url)


class TestDbSessionFixture:
    """Pins that the shared test database is migrated and usable."""

    def test_session_sees_migrated_schema(self, db_session: Session) -> None:
        """Positive: the session database is at head with pgvector enabled."""
        version = db_session.scalar(text("SELECT version_num FROM alembic_version"))
        assert version == db_main.head_revision()
        assert db_session.scalar(
            text("SELECT count(*) FROM pg_extension WHERE extname = 'vector'")
        ) == 1

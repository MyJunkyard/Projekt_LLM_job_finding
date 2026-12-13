"""Postgres test service fixtures, loaded by tests/conftest.py as a plugin.

The service's admin URL comes from ``JOB_FINDER_TEST_DATABASE_URL``. If that
is unset but ``JOB_FINDER_DB_PASSWORD`` is set, the Docker Postgres from
``docker-compose.yml`` (``127.0.0.1:5433``) is used. Each session creates a
throwaway database, migrates it to head and drops it at the end. Tests that
use a database fixture get the ``db`` marker automatically. If the service is
unreachable they fail when ``CI`` is set, and skip otherwise.
"""

import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from sqlalchemy import URL, Engine, create_engine, make_url, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from job_finder.db import migrate
from job_finder.db.engine import safe_url

#: Admin URL of the Postgres test service; kept when tests clear the
#: developer's ``JOB_FINDER_*`` settings.
TEST_DB_URL_ENV = "JOB_FINDER_TEST_DATABASE_URL"
# Fixtures that need the Postgres test service; tests using them get `db`.
_DB_FIXTURES = frozenset(
    {"pg_admin_url", "pg_engine", "db_session", "fresh_db_url", "migrated_db_url"}
)
# Admin URL of the Postgres test service, resolved in pytest_configure.
_test_db_admin_url: URL | None = None


def _resolve_test_db_admin_url() -> URL | None:
    explicit = os.environ.get(TEST_DB_URL_ENV)
    if explicit:
        return make_url(explicit)
    password = os.environ.get("JOB_FINDER_DB_PASSWORD")
    if password:
        return URL.create(
            "postgresql+psycopg",
            username="job_finder",
            password=password,
            host="127.0.0.1",
            port=5433,
            database="postgres",
        )
    return None


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config: pytest.Config) -> None:
    """Resolve the test DB URL before conftest clears the app env vars."""
    global _test_db_admin_url
    _test_db_admin_url = _resolve_test_db_admin_url()


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Mark tests that use a database fixture with `db`."""
    for item in items:
        if _DB_FIXTURES & set(getattr(item, "fixturenames", ())):
            item.add_marker(pytest.mark.db)


def _service_unavailable(reason: str) -> None:
    """Fail in CI, skip locally: CI must never silently drop db tests."""
    if os.environ.get("CI"):
        pytest.fail(f"Postgres test service required in CI: {reason}")
    pytest.skip(f"Postgres test service unavailable: {reason}")


def _admin_engine(admin_url: URL) -> Engine:
    return create_engine(
        admin_url, isolation_level="AUTOCOMMIT", connect_args={"connect_timeout": 3}
    )


@contextmanager
def _throwaway_database(admin_url: URL) -> Iterator[URL]:
    """Create an empty database, yield its URL, drop it afterwards."""
    name = f"job_finder_test_{uuid.uuid4().hex[:12]}"
    engine = _admin_engine(admin_url)
    try:
        with engine.connect() as connection:
            connection.execute(text(f'CREATE DATABASE "{name}"'))
        yield admin_url.set(database=name)
    finally:
        with engine.connect() as connection:
            connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        engine.dispose()


@pytest.fixture(scope="session")
def pg_admin_url() -> URL:
    """Admin URL of a reachable Postgres test service, else fail (CI) or skip."""
    if _test_db_admin_url is None:
        _service_unavailable(
            f"set {TEST_DB_URL_ENV}, or JOB_FINDER_DB_PASSWORD for the "
            "Docker Postgres on 127.0.0.1:5433 (`make up`)"
        )
    assert _test_db_admin_url is not None
    engine = _admin_engine(_test_db_admin_url)
    try:
        with engine.connect():
            pass
    except OperationalError as e:
        _service_unavailable(
            f"cannot connect to {safe_url(_test_db_admin_url)} ({e.orig}); "
            "run `make up`"
        )
    finally:
        engine.dispose()
    return _test_db_admin_url


@pytest.fixture(scope="session")
def pg_engine(pg_admin_url: URL) -> Iterator[Engine]:
    """Engine on a session-wide throwaway database migrated to head."""
    with _throwaway_database(pg_admin_url) as url:
        migrate.upgrade(url)
        engine = create_engine(url)
        try:
            yield engine
        finally:
            engine.dispose()


@pytest.fixture
def db_session(pg_engine: Engine) -> Iterator[Session]:
    """Session whose work, including commits, is rolled back after the test."""
    with pg_engine.connect() as connection:
        transaction = connection.begin()
        session = Session(bind=connection, join_transaction_mode="create_savepoint")
        try:
            yield session
        finally:
            session.close()
            transaction.rollback()


@pytest.fixture
def fresh_db_url(pg_admin_url: URL) -> Iterator[URL]:
    """URL of an empty, unmigrated database for this test only."""
    with _throwaway_database(pg_admin_url) as url:
        yield url


@pytest.fixture
def migrated_db_url(fresh_db_url: URL) -> URL:
    """URL of an empty database migrated to head, for this test only.

    Use it when the test must really commit, e.g. to run checks deferred to
    commit time, or to drive the CLI.
    """
    migrate.upgrade(fresh_db_url)
    return fresh_db_url


def write_db_config(url: URL, directory: Path) -> Path:
    """Write a config file for the database at ``url`` and export its password.

    Returns:
        The path of the written ``params.yaml``.
    """
    os.environ["JOB_FINDER_DB_PASSWORD"] = url.password or ""
    path = directory / "params.yaml"
    path.write_text(
        "database:\n"
        f"  host: {url.host}\n"
        f"  port: {url.port}\n"
        f"  name: {url.database}\n"
        f"  user: {url.username}\n",
        encoding="utf-8",
    )
    return path

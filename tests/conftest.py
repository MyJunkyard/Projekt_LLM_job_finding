"""Shared fixtures, hermeticity guards and layer markers for the test suite.

- Layer markers (``unit``, ``integration``, ``functional``) come from the first
  directory under ``tests/``; test modules never declare them.
- Autouse guards keep every test hermetic: it runs in its own ``tmp_path``,
  without the developer's ``JOB_FINDER_*`` environment, and its log output
  goes to ``tmp_path`` instead of the project log.
- A session guard fails the run if anything new appears in the repo root or
  in the default output directories.

Database tests use the Postgres test service through the fixtures below. Its
admin URL comes from ``JOB_FINDER_TEST_DATABASE_URL``. If that is unset but
``JOB_FINDER_DB_PASSWORD`` is set, the Docker Postgres from
``docker-compose.yml`` (``127.0.0.1:5433``) is used. Each session creates a
throwaway database, migrates it to head and drops it at the end. Tests that
use a database fixture get the ``db`` marker automatically. If the service is
unreachable they fail when ``CI`` is set, and skip otherwise.
"""

import hashlib
import os
import uuid
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest import mock

import pytest
import yaml
from sqlalchemy import URL, Engine, create_engine, make_url, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from job_finder.common import logsetup
from job_finder.config.models import AppConfig
from job_finder.db import main as db_main
from job_finder.db.engine import safe_url

REPO_ROOT = Path(__file__).resolve().parents[1]
TESTS_DIR = Path(__file__).resolve().parent

_LAYER_DIRS = ("unit", "integration", "functional")
_APP_ENV_PREFIX = "JOB_FINDER_"
_TEST_DB_URL_ENV = "JOB_FINDER_TEST_DATABASE_URL"
# Test-only settings that tests themselves need; they are kept, not removed.
_KEEP_ENV_VARS = frozenset({_TEST_DB_URL_ENV})
# Fixtures that need the Postgres test service; tests using them get `db`.
_DB_FIXTURES = frozenset({"pg_admin_url", "pg_engine", "db_session", "fresh_db_url"})
# Admin URL of the Postgres test service, resolved in pytest_configure.
_test_db_admin_url: URL | None = None

# Output directories a run may write to; any new file in them is a failure.
_OUTPUT_DIRS = ("data", "logs", "reports")
# Entries in the repo root that tools legitimately create during a test run.
_ALLOWED_ROOT_ENTRIES = frozenset(
    {"__pycache__", ".pytest_cache", ".coverage", ".mypy_cache", ".ruff_cache"}
)
# Folders that third-party libraries write by default; extend when adding one.
_TOOL_ARTIFACT_DIRS: tuple[str, ...] = ()

_saved_app_env: dict[str, str] = {}


def _app_env_vars() -> list[str]:
    return [
        name
        for name in os.environ
        if name.startswith(_APP_ENV_PREFIX) and name not in _KEEP_ENV_VARS
    ]


def _resolve_test_db_admin_url() -> URL | None:
    explicit = os.environ.get(_TEST_DB_URL_ENV)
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


def pytest_configure(config: pytest.Config) -> None:
    """Resolve the test DB URL, then remove app env vars before collection."""
    global _test_db_admin_url
    _test_db_admin_url = _resolve_test_db_admin_url()
    for name in _app_env_vars():
        _saved_app_env[name] = os.environ.pop(name)


def pytest_unconfigure(config: pytest.Config) -> None:
    """Restore the app env vars removed in :func:`pytest_configure`."""
    os.environ.update(_saved_app_env)
    _saved_app_env.clear()


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Mark tests by layer directory, and with `db` if they use a DB fixture."""
    for item in items:
        if _DB_FIXTURES & set(getattr(item, "fixturenames", ())):
            item.add_marker(pytest.mark.db)
        try:
            layer = item.path.relative_to(TESTS_DIR).parts[0]
        except ValueError:
            continue
        if layer in _LAYER_DIRS:
            item.add_marker(getattr(pytest.mark, layer))


@pytest.fixture(autouse=True)
def _isolated_cwd(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run every test in its own tmp_path, so relative defaults can't hit real files."""
    monkeypatch.chdir(tmp_path)


@pytest.fixture(autouse=True)
def _clean_env() -> Iterator[None]:
    """Hide the developer's JOB_FINDER_* settings and restore os.environ afterwards."""
    with mock.patch.dict(os.environ):
        for name in _app_env_vars():
            del os.environ[name]
        yield


@pytest.fixture(autouse=True)
def _no_project_log_pollution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    """Send the default log file to tmp_path and close package log handlers after."""
    logsetup.remove_handlers()
    monkeypatch.setattr(logsetup, "DEFAULT_LOG_FILE", tmp_path / "logs" / "test.log")
    yield
    logsetup.remove_handlers()


def _snapshot_repo() -> set[str]:
    entries = {entry.name for entry in REPO_ROOT.iterdir()}
    for name in _OUTPUT_DIRS:
        out_dir = REPO_ROOT / name
        if out_dir.is_dir():
            entries.update(
                str(path.relative_to(REPO_ROOT)) for path in out_dir.rglob("*")
            )
    return entries


@pytest.fixture(scope="session", autouse=True)
def _no_writes_into_repo() -> Iterator[None]:
    """Fail the session if tests created anything in the repo root or output dirs."""
    before = _snapshot_repo()
    yield
    new = sorted(_snapshot_repo() - before - _ALLOWED_ROOT_ENTRIES)
    new = [name for name in new if not name.startswith(".coverage")]
    tool_dirs = [name for name in new if name in _TOOL_ARTIFACT_DIRS]
    if tool_dirs:
        pytest.fail(
            f"a library wrote its default folder(s) {tool_dirs} into the repo; "
            "turn its file output off or point it at tmp_path"
        )
    if new:
        pytest.fail(f"tests wrote into the repo: {new}; write to tmp_path instead")


@pytest.fixture
def repo_root() -> Path:
    """The repository root, for reading tracked files such as the config template."""
    return REPO_ROOT


@pytest.fixture
def sample_config() -> AppConfig:
    """A small, validated config with the defaults."""
    return AppConfig()


# --- Eval sets ------------------------------------------------------------

#: ``write_evalset(postings, directory=None, **manifest_fields) -> directory``
EvalsetWriter = Callable[..., Path]


@pytest.fixture
def write_evalset(tmp_path: Path) -> EvalsetWriter:
    """Factory that writes a valid eval set (manifest + raw files) under tmp_path.

    Each posting is an id (``"pl-001"``) or a dict of manifest fields with an
    ``id``; a ``text`` key sets the raw file's content. Missing fields get
    valid defaults, including the sha256 of the written file. Keyword
    arguments override top-level manifest fields (default: a synthetic,
    incomplete set with targets 1/0).
    """

    def _write(
        postings: Sequence[str | dict[str, Any]] = ("pl-001", "en-001", "de-001"),
        directory: Path | None = None,
        **manifest: Any,
    ) -> Path:
        directory = directory or tmp_path / "evalset"
        (directory / "raw").mkdir(parents=True, exist_ok=True)
        synthetic = manifest.get("synthetic", True)
        entries = []
        for item in postings:
            fields = {"id": item} if isinstance(item, str) else dict(item)
            posting_id = fields["id"]
            fields.setdefault("language", posting_id[:2])
            fields.setdefault("source", "synthetic" if synthetic else "example-board")
            if not synthetic:
                fields.setdefault("url", f"https://jobs.example.com/{posting_id}")
            fields.setdefault("captured_at", "2026-12-09")
            fields.setdefault("raw_file", f"raw/{posting_id}.txt")
            fields.setdefault("split", "dev")
            path = directory / fields["raw_file"]
            path.write_bytes(fields.pop("text", f"Posting {posting_id}\n").encode())
            fields.setdefault("sha256", hashlib.sha256(path.read_bytes()).hexdigest())
            entries.append(fields)
        data = {
            "version": 1,
            "name": "test",
            "synthetic": synthetic,
            "complete": False,
            "targets": {"per_language": 1, "heldout_per_language": 0},
            "postings": entries,
        } | manifest
        (directory / "manifest.yaml").write_text(
            yaml.safe_dump(data, sort_keys=False), encoding="utf-8"
        )
        return directory

    return _write


# --- Postgres test service -------------------------------------------------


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
            f"set {_TEST_DB_URL_ENV}, or JOB_FINDER_DB_PASSWORD for the "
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
        db_main.upgrade(url)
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

"""Shared fixtures, hermeticity guards and layer markers for the test suite.

- Layer markers (``unit``, ``integration``, ``functional``) come from the first
  directory under ``tests/``; test modules never declare them.
- Autouse guards keep every test hermetic: it runs in its own ``tmp_path``,
  without the developer's ``JOB_FINDER_*`` environment, and its log output
  goes to ``tmp_path`` instead of the project log.
- A session guard fails the run if anything new appears in the repo root or
  in the default output directories.

Database fixtures (the Postgres test service, throwaway databases, the
``db`` marker) are in tests/fixtures/db.py, loaded below as a plugin.
"""

import hashlib
import os
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Any
from unittest import mock

import pytest
import yaml
from sqlalchemy.orm import Session

from job_finder.common import logsetup
from job_finder.config.models import AppConfig
from job_finder.profile import repository
from job_finder.profile.changes import plan_import
from job_finder.profile.ids import KnownIds
from job_finder.profile.model import MasterProfile
from job_finder.profile.yaml_file import load_profile

pytest_plugins = ["tests.fixtures.db"]

REPO_ROOT = Path(__file__).resolve().parents[1]
TESTS_DIR = Path(__file__).resolve().parent
#: The committed fictional profile used by profile tests.
PERSONA_PATH = TESTS_DIR / "fixtures" / "profile" / "synthetic_persona.yaml"

_LAYER_DIRS = ("unit", "integration", "functional")
_APP_ENV_PREFIX = "JOB_FINDER_"
# Test-only settings (the test DB URL) are kept, not removed.
_KEEP_ENV_PREFIX = "JOB_FINDER_TEST_"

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
        if name.startswith(_APP_ENV_PREFIX)
        and not name.startswith(_KEEP_ENV_PREFIX)
    ]


def pytest_configure(config: pytest.Config) -> None:
    """Remove the app env vars before collection (the DB URL is resolved first)."""
    for name in _app_env_vars():
        _saved_app_env[name] = os.environ.pop(name)


def pytest_unconfigure(config: pytest.Config) -> None:
    """Restore the app env vars removed in :func:`pytest_configure`."""
    os.environ.update(_saved_app_env)
    _saved_app_env.clear()


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Mark tests by layer directory."""
    for item in items:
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


def write_config(directory: Path, text: str = "logging:\n  level: INFO\n") -> Path:
    """Write ``params.yaml`` with ``text`` into ``directory`` and return its path."""
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "params.yaml"
    path.write_text(text, encoding="utf-8")
    return path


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


# --- Profile ----------------------------------------------------------------


@pytest.fixture
def persona_path() -> Path:
    """Path of the committed synthetic persona (read-only)."""
    return PERSONA_PATH


@pytest.fixture
def persona() -> MasterProfile:
    """The synthetic persona, loaded and validated."""
    return load_profile(PERSONA_PATH)


@pytest.fixture
def seeded(db_session: Session, persona: MasterProfile) -> Session:
    """The test session with the persona imported (translations hashed)."""
    repository.write_profile(db_session, plan_import(None, persona, KnownIds()).profile)
    return db_session

"""Shared fixtures, hermeticity guards and layer markers for the test suite.

- Layer markers (``unit``, ``integration``, ``functional``) come from the first
  directory under ``tests/``; test modules never declare them.
- Autouse guards keep every test hermetic: it runs in its own ``tmp_path``,
  without the developer's ``JOB_FINDER_*`` environment, and its log output
  goes to ``tmp_path`` instead of the project log.
- A session guard fails the run if anything new appears in the repo root or
  in the default output directories.
"""

import os
from collections.abc import Iterator
from pathlib import Path
from unittest import mock

import pytest

from job_finder.common import logsetup
from job_finder.config.models import AppConfig

REPO_ROOT = Path(__file__).resolve().parents[1]
TESTS_DIR = Path(__file__).resolve().parent

_LAYER_DIRS = ("unit", "integration", "functional")
_APP_ENV_PREFIX = "JOB_FINDER_"
# Test-only settings that tests themselves need; they are kept, not removed.
_KEEP_ENV_VARS = frozenset({"JOB_FINDER_TEST_DATABASE_URL"})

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


def pytest_configure(config: pytest.Config) -> None:
    """Remove app env vars before collection; some modules read them at import."""
    for name in _app_env_vars():
        _saved_app_env[name] = os.environ.pop(name)


def pytest_unconfigure(config: pytest.Config) -> None:
    """Restore the app env vars removed in :func:`pytest_configure`."""
    os.environ.update(_saved_app_env)
    _saved_app_env.clear()


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Mark each test with the layer named by its first directory under tests/."""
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


@pytest.fixture
def sample_config() -> AppConfig:
    """A small, validated config with the defaults."""
    return AppConfig()

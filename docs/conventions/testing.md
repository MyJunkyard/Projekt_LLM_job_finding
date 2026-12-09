# Testing

pytest with pytest-cov. The suite has three layers, is hermetic, and needs
≥ 80% branch coverage of the package in CI.

## Layout

Tests mirror the package: `<pkg>/<sub>/<module>.py` maps to
`tests/unit/<sub>/test_<module>.py`.

```
tests/
├── conftest.py              # shared fixtures + hermeticity guards + layer markers
├── unit/
│   ├── test_contracts.py    # stage-boundary schema contracts
│   ├── test_cli.py          # CLI dispatch
│   └── <sub>/test_<module>.py
├── integration/             # multi-module flows, mocked services, one file per flow
│   └── test_pipeline_<a>_<b>.py
└── functional/
    └── test_end_to_end.py   # full pipeline smoke run on synthetic data
```

Every test directory has an `__init__.py`.

## Markers

In `pyproject.toml`, with `--strict-markers --strict-config`:

```toml
[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = ["-v", "--strict-markers", "--strict-config"]
markers = [
    "unit: unit tests (fast, no external services)",
    "integration: integration tests (mocked services, multi-module)",
    "functional: functional / end-to-end tests",
    "local_data: needs git-ignored local files; skipped in CI",
    # one marker per optional extra, e.g.
    "deep: needs the [deep] extra",
]
```

- **Layer markers are applied by directory** in `conftest.py`
  (`pytest_collection_modifyitems`: the first directory under `tests/` picks
  the marker), so modules never declare `pytestmark` for their layer.
- Tests that need an optional extra get the extra's marker **and**
  `pytest.importorskip(...)`.
- Tests that need gitignored local files get `local_data` and skip when the
  files are absent.

## Writing tests

- **Use test classes**, one per function or behaviour (`class TestFixedSplit:`),
  each with a one-line docstring saying what it pins.
- **Every function gets a positive and a negative case.** When a test method
  has a docstring, it starts with `Positive:` or `Negative:`:

  ```python
  def test_masks_unchanged(self, sample_df):
      """Positive: one delivery day per split, every row covered."""

  def test_unresolved_split_raises(self):
      """Negative: masking an unresolved rolling split raises ValueError."""
  ```

- Test **intended behaviour**, not implementation. Check schema, frequency
  and invariants for generated data, and compare against hand-computed values
  for maths. Don't pin incidental exact outputs.
- Use `@pytest.mark.parametrize` instead of copy-pasted cases.
- Use `pytest.raises(Err, match="...")` for negative cases, matching the
  actionable part of the message.
- Each test module starts with a docstring:
  `"""Unit tests for <sub>/<module>.py — <what is pinned>."""`
- Small module-local builders (`_fixed(**kw)`, `_hourly(start, days)`) are
  fine. Promote them to `conftest.py` once two modules need them.

## Fixtures, not configuration

- Tests **never** read the real `params.yaml` or real data. `conftest.py`
  provides small, deterministic, in-memory fixtures (`sample_config` as a
  validated pydantic model, `sample_df`, `tmp_path`-based artifact
  directories). Fixtures are function-scoped, so tests may mutate them.
- To read a tracked repo file (e.g. the config template), use the
  `repo_root` fixture, never a relative path.

## Hermeticity (autouse, in `conftest.py`)

- `_isolated_cwd`: `monkeypatch.chdir(tmp_path)` for every test, so relative
  config defaults can't resolve to the developer's local data.
- `_clean_env`: `mock.patch.dict(os.environ)` plus removal of the app's env
  vars (config path, API keys, tracking URI). `pytest_configure` removes the
  same vars before collection, because some modules read config at import.
  `pytest_unconfigure` restores them.
- `_no_project_log_pollution`: points the default log file at `tmp_path`
  and detaches existing `FileHandler`s from the package loggers. It closes
  the handlers afterwards, which matters for Windows file locks.
- `_no_writes_into_repo` (session scope): snapshots the repo root entries
  and every file under the default output dirs (`data/`, `logs/`, `models/`,
  `reports/`, ...) before and after the session, and fails the run if
  anything new appeared. It allows `__pycache__`, `.pytest_cache` and
  `.coverage`. It has a dedicated message for known library folders
  (`_TOOL_ARTIFACT_DIRS = ("catboost_info", "lightning_logs")`); extend that
  tuple when you add a library that writes such a folder.

## Mocking

- External services (tracking server, HTTP APIs, cloud) are mocked with
  `unittest.mock`. No network in tests.
- Test FastAPI with `TestClient` and a mocked model.
- The functional smoke test runs the real chain on synthetic data, with only
  the external services mocked.

## Coverage

```toml
[tool.coverage.run]
source = ["<pkg>"]
branch = true

[tool.coverage.report]
show_missing = true
skip_covered = true
exclude_lines = ["pragma: no cover", "raise NotImplementedError", "if __name__ == .__main__.:"]
```

CI runs `pytest tests/ --cov=<pkg> --cov-report=term-missing --cov-fail-under=80`
with **all extras installed**, so the optional-dependency tests run and count
towards coverage. Target edge cases explicitly (boundaries, zero masks, DST
switches, empty input).

## CI parity check

To check that the suite passes in a clean checkout (no gitignored local
files), copy only tracked and unignored files to the scratchpad and run
there:

```bash
git ls-files -co --exclude-standard | tar -cf - -T - | (cd "$SCRATCH/ci_copy" && tar -xf -)
cd "$SCRATCH/ci_copy" && make init && pytest tests/
```

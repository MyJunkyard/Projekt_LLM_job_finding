# job_finder developer commands.
#
# Prerequisites: GNU Make (Windows: `choco install make` or `scoop install make`;
# it runs recipes with Git's sh.exe), Python 3.14 with the venv activated, and
# `pip install -e ".[dev]" -c constraints.txt`.
# Run every target from the repo root.

PYTHON ?= python
LINT_PATHS := src/job_finder tests scripts

.PHONY: help init check-config lint test lock clean

help:
	@echo "Targets: init check-config lint test lock clean"

## Create local config copies from the committed templates (never overwrites).
init:
	$(PYTHON) scripts/init_local.py

## Fail early, with a hint, if the local config is missing or invalid.
check-config:
	@if [ ! -f params.yaml ] && [ -z "$$JOB_FINDER_CONFIG" ]; then echo "params.yaml not found; run 'make init'"; exit 1; fi
	$(PYTHON) -m job_finder check-config

lint:
	$(PYTHON) -m ruff check $(LINT_PATHS)
	$(PYTHON) -m mypy

test:
	$(PYTHON) -m pytest tests/ --cov=src/job_finder --cov-report=term-missing --cov-fail-under=80

## Snapshot exact versions into constraints.txt; run after upgrades once tests pass.
lock:
	$(PYTHON) scripts/lock.py

clean:
	$(PYTHON) -c "import shutil, pathlib; [shutil.rmtree(d, ignore_errors=True) for d in ('.pytest_cache', '.mypy_cache', '.ruff_cache', 'htmlcov')]; pathlib.Path('.coverage').unlink(missing_ok=True)"

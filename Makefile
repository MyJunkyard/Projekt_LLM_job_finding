# job_finder developer commands.
#
# Prerequisites: GNU Make (Windows: `choco install make` or `scoop install make`;
# it runs recipes with Git's sh.exe), Python 3.14 with the venv activated,
# `pip install -e ".[dev]" -c constraints.txt`, and Docker for the database.
# The database password must be set twice, to the same value: POSTGRES_PASSWORD
# in secrets/.env (for docker compose) and the JOB_FINDER_DB_PASSWORD
# environment variable (for the app and the tests).
# Run every target from the repo root.

PYTHON ?= python
LINT_PATHS := src/job_finder tests scripts
COMPOSE := docker compose --env-file secrets/.env
# The personal profile file (gitignored); override with PROFILE=path.
PROFILE ?= data/profile/profile.yaml

.PHONY: help init check-config check-env lint test lock up down db-migrate db-revision db-check db-shell evalset-check profile-import profile-export profile-backup clean

help:
	@echo "Targets: init check-config check-env lint test lock up down db-migrate db-revision db-check db-shell evalset-check profile-import profile-export profile-backup clean"

## Create local config copies from the committed templates (never overwrites).
init:
	$(PYTHON) scripts/init_local.py

## Fail early, with a hint, if the local config is missing or invalid.
check-config:
	@if [ ! -f params.yaml ] && [ -z "$$JOB_FINDER_CONFIG" ]; then echo "params.yaml not found; run 'make init'"; exit 1; fi
	$(PYTHON) -m job_finder check-config

## Fail early, with a hint, if the database secrets are missing.
check-env:
	@if [ ! -f secrets/.env ]; then echo "secrets/.env not found; run 'make init' and set POSTGRES_PASSWORD in it"; exit 1; fi
	@if ! grep -qE '^POSTGRES_PASSWORD=.+' secrets/.env; then echo "POSTGRES_PASSWORD is empty in secrets/.env; set a password"; exit 1; fi
	@if [ -z "$$JOB_FINDER_DB_PASSWORD" ]; then echo "JOB_FINDER_DB_PASSWORD is not set; set it to the POSTGRES_PASSWORD value in secrets/.env"; exit 1; fi
	@echo "database secrets present"

lint:
	$(PYTHON) -m ruff check $(LINT_PATHS)
	$(PYTHON) -m mypy

## Database tests run against the Docker Postgres (`make up`); they skip if it's down.
test:
	$(PYTHON) -m pytest tests/ --cov=src/job_finder --cov-report=term-missing --cov-fail-under=80

## Snapshot exact versions into constraints.txt; run after upgrades once tests pass.
lock:
	$(PYTHON) scripts/lock.py

## Start Postgres and wait until it is healthy.
up: check-env
	$(COMPOSE) up -d --wait db

down:
	$(COMPOSE) down

db-migrate: check-config
	$(PYTHON) -m job_finder db migrate

## Autogenerate a migration from model changes: make db-revision M="add postings"
db-revision: check-config
	@if [ -z "$(M)" ]; then echo 'usage: make db-revision M="short description"'; exit 1; fi
	$(PYTHON) -m job_finder db revision -m "$(M)"

db-check: check-config
	$(PYTHON) -m job_finder db check

## Check the eval sets (synthetic, and the local real set) against their manifests.
evalset-check: check-config
	$(PYTHON) -m job_finder evalset check

## Load the local profile file into the database (shows the changes, asks first).
profile-import: check-config
	$(PYTHON) -m job_finder profile import $(PROFILE)

## Write the profile from the database to the local profile file.
profile-export: check-config
	$(PYTHON) -m job_finder profile export $(PROFILE)

## Export the profile and dump the whole database into data/profile/.
profile-backup: profile-export
	$(COMPOSE) exec -T db pg_dump -U job_finder -d job_finder > data/profile/job_finder_$$(date +%Y%m%d).sql
	@echo "backup written to data/profile/; copy it off this machine"

db-shell:
	$(COMPOSE) exec db psql -U job_finder -d job_finder

clean:
	$(PYTHON) -c "import shutil, pathlib; [shutil.rmtree(d, ignore_errors=True) for d in ('.pytest_cache', '.mypy_cache', '.ruff_cache', 'htmlcov')]; pathlib.Path('.coverage').unlink(missing_ok=True)"

# job_finder

An assistant that finds suitable job offers on the EU market and tailors a CV
and cover letter to a chosen offer. It uses free, swappable LLMs, running
locally through Ollama first. It is also a learning project for LLM pipelines,
structured output, tool calling, evals and permissions. Nothing is sent or
submitted without explicit human approval, and personal data never leaves the
machine.

> **Status:** early scaffold (build step 0). The pipeline stages below are
> planned; see [docs/PROJECT_BRIEF.md](docs/PROJECT_BRIEF.md) for the design
> and build order.

## Overview

### Pipeline stages

1. **Collect** job postings (APIs, e-mail alerts, one-click capture). No LLM.
2. **Extract** structured data from each posting (LLM, schema-constrained).
3. **Match and score** postings against the master profile.
4. **Tailor** the CV (selection) and cover letter (planned, bounded prose).
5. **Review** by the human, then render to PDF with Typst.

## Prerequisites

- Python 3.14
- GNU Make (Windows: `choco install make` or `scoop install make`)
- Docker (PostgreSQL with pgvector runs in a container)
- Ollama, from later build steps

## Installation

```bash
python -m venv .venv          # Windows: py -3.14 -m venv .venv
source .venv/bin/activate     # Windows (Git Bash): source .venv/Scripts/activate
pip install -e ".[dev]" -c constraints.txt
make init
```

## Configuration

`params.example.yaml` is the committed template with the defaults.
`make init` copies it to `params.yaml` (local, gitignored) and never
overwrites an existing copy. The active config is chosen in this order:
`--config PATH`, then the `JOB_FINDER_CONFIG` environment variable, then
`./params.yaml`. Secrets never go in config files; they come from environment
variables.

### Database

PostgreSQL 18 with pgvector runs from `docker-compose.yml`, published on
`127.0.0.1:5433` (5433 so it doesn't clash with a native Postgres on 5432).
Set one password in two places:

1. `POSTGRES_PASSWORD` in `secrets/.env` (created by `make init`), which
   docker compose reads.
2. The `JOB_FINDER_DB_PASSWORD` environment variable, which the app and the
   tests read. Nothing loads `secrets/.env` automatically.

```bash
make up            # start Postgres and wait until it is healthy
make db-migrate    # upgrade the schema to the newest revision
```

## Usage

```bash
python -m job_finder [--config PATH] <command>
python -m job_finder check-config     # load and validate the config
python -m job_finder db migrate       # upgrade the schema (default: head)
python -m job_finder db revision -m "add postings"   # autogenerate a migration
python -m job_finder db check         # fail if models need a new migration
python -m job_finder evalset check [--set synthetic|real]   # check eval sets
```

The schema is defined by SQLAlchemy models in `src/job_finder/db/models/`.
Alembic migrations in `src/job_finder/db/migrations/versions/` are generated
from them; review each generated revision before committing it.

### Eval sets

The eval set is about 30 real postings (10 per language) that model and
prompt choices are measured on. It stays local in `data/evalsets/real/`.
The repo holds only 9 fictional postings in `evalsets/synthetic/`, which CI
checks. [docs/evalset_guide.md](docs/evalset_guide.md) describes how to
collect postings and fill the manifest.

### Run tests

```bash
make lint    # ruff + mypy
make test    # pytest with branch coverage (fails under 80%)
```

Database tests create a throwaway database on the Docker Postgres and drop it
afterwards. Locally they skip with a hint when Postgres is down; in CI they
run against a Postgres service container and fail if it is missing.

## Makefile reference

| Target | What it does |
|---|---|
| `init` | Create local config copies from the committed templates |
| `check-config` | Fail early, with a hint, if the config is missing or invalid |
| `lint` | `ruff check` and `mypy` |
| `test` | The test suite with coverage |
| `check-env` | Fail early, with a hint, if the database password is missing |
| `lock` | Snapshot exact versions into `constraints.txt` |
| `up` / `down` | Start (and wait for) / stop the Postgres container |
| `db-migrate` | Upgrade the schema to the newest revision |
| `db-revision M="..."` | Autogenerate a migration from model changes |
| `db-check` | Fail if the models need a migration |
| `db-shell` | Open `psql` in the container |
| `evalset-check` | Check the eval sets against their manifests |
| `clean` | Remove tool caches |

## Project structure

```
src/job_finder/      the package
  cli.py             `python -m job_finder` commands
  config/            config models and the config loader
  common/            shared modules (logging setup)
  db/                engine, models, Alembic migrations
  evalset/           eval-set manifest format and checker
evalsets/            synthetic eval set and the real-set template
tests/               unit/, integration/, functional/ (marker per directory)
scripts/             developer helper scripts used by the Makefile
docs/                project brief, conventions, plans, guides
```

## What's committed vs. local

Authored files (code, tests, docs, templates) are committed. Generated output
(`data/`, `logs/`, `reports/`), secrets (`secrets/`), the local
`params.yaml` and private notes (`docs/local/`) are not. Real job postings
used for evaluation stay local; the repo holds only synthetic examples.

## License

[MIT](LICENSE)

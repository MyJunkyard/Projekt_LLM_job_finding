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
- Docker (for PostgreSQL with pgvector) and Ollama, from later build steps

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

## Usage

```bash
python -m job_finder [--config PATH] <command>
python -m job_finder check-config     # load and validate the config
```

### Run tests

```bash
make lint    # ruff + mypy
make test    # pytest with branch coverage (fails under 80%)
```

## Makefile reference

| Target | What it does |
|---|---|
| `init` | Create local config copies from the committed templates |
| `check-config` | Fail early, with a hint, if the config is missing or invalid |
| `lint` | `ruff check` and `mypy` |
| `test` | The test suite with coverage |
| `lock` | Snapshot exact versions into `constraints.txt` |
| `clean` | Remove tool caches |

## Project structure

```
src/job_finder/      the package
  cli.py             `python -m job_finder` commands
  config/            config models and the only YAML loader
  common/            shared modules (logging setup)
tests/               unit/, integration/, functional/ (marker per directory)
scripts/             developer helper scripts used by the Makefile
docs/                project brief, conventions, plans
```

## What's committed vs. local

Authored files (code, tests, docs, templates) are committed. Generated output
(`data/`, `logs/`, `reports/`), secrets (`secrets/`), the local
`params.yaml` and private notes (`docs/local/`) are not. Real job postings
used for evaluation stay local; the repo holds only synthetic examples.

## License

[MIT](LICENSE)

# Step 0 Implementation Plan — Foundations

> **Source:** [docs/PROJECT_BRIEF.md](PROJECT_BRIEF.md) §9 step 0 (plus §6.3, §8), `CLAUDE.md` overrides, `docs/conventions/`, user answers of 2026-12-09.
>
> **Goal:** a public, clean repo with a working skeleton that the later build steps plug into:
> - a repo scaffold (src layout, CLI, config, logging, hermetic tests, Makefile, CI) that passes lint, mypy and ≥ 80% branch coverage;
> - Postgres (pgvector) in Docker locally and as a CI service, with SQLAlchemy 2 + Alembic migrations and a throwaway test database per session;
> - an eval-set format, with a committed synthetic set and a local set of ~30 real postings (10 per language, held-out part) checked by a CLI command;
> - the master-profile design (`docs/profile_model.md`), then its Postgres schema and a synthetic persona dataset.
>
> **Checkpoint:** a clean CI-parity copy runs `make init && make up && make db-migrate && make test` green; GitHub Actions is green on `main`; `docs/profile_model.md` is approved; `python -m job_finder evalset check` passes on the local real set (30 postings, ≥ 3 held-out per language).
>
> **Date:** 2026-12-09
>
> **Scope note:** out of scope: LLM calls, the Ollama adapter and its CI job (step 1), `JobPosting` schema and gold labels (step 1/3), eval runner and CI gate (step 3), `.wslconfig` edits (the user does them; see run book).

---

## Context

Build step 0 has four parts: decisions D1–D13 (✅ done 2026-12-09), the master-profile design session, the hand-collected eval set, and the repo scaffold with CI. The repo currently holds only docs (no git, no code). Everything later (extraction in step 1, eval harness in step 3) assumes this skeleton, the DB layer and the eval-set format exist.

## 0. Current-state audit

| Item | Status | Evidence / what's missing |
|---|---|---|
| Decisions D1–D13 | ✅ | Brief review of 2026-12-09, A.2 (private notes, `docs/local/`) |
| Profile design → `docs/profile_model.md` | ❌ | Starting notes only, in brief §6.3 |
| Postgres schema + synthetic dataset | ❌ | — |
| 30 postings, held-out part | ❌ | — |
| Repo scaffold + CI | ❌ | Not a git repo; no code |
| Stray folder `.approval_tests_temp/` (empty `.approved_files.log`) in repo root | ⚠️ | Unknown origin (likely an editor extension). Ask the user, then remove it at the source. Don't gitignore it. |

Environment found: Python 3.15/3.14/3.11 (PATH has 3.11), GNU make (choco), Docker 28.3, Ollama 0.40.17, git 2.43, no `gh`. **A native PostgreSQL 17 service is listening on 5432**, so the Docker Postgres maps to host port **5433**. No `~/.wslconfig`.

## 1. Decisions taken for this step

| ID | Decision | Status |
|---|---|---|
| S0-1 | `docs/` is committed (overrides repo-and-tooling.md class 5). Personal scratch notes go in `docs/local/` (ignored). | approved 2026-12-09 |
| S0-2 | Public GitHub repo (portfolio), MIT license. | approved 2026-12-09 |
| S0-3 | Python 3.14 for venv, CI and `requires-python = ">=3.14,<3.15"`. | approved 2026-12-09 |
| S0-4 | SQLAlchemy 2 for DB access, Alembic for migrations, psycopg 3 driver (`postgresql+psycopg://`). | approved 2026-12-09 |
| S0-5 | Real postings, their gold labels and recordings of model output on them stay **local** (gitignored `data/evalsets/real/`). CI replay runs on **committed synthetic postings** and real-model recordings on those. | approved 2026-12-09 |
| S0-6 | Schema source of truth: SQLAlchemy 2 typed declarative models (`Mapped[...]`). Alembic autogenerates, a human reviews each revision. Alembic is driven from the CLI (`python -m job_finder db …`), configured in code, with no `alembic.ini` in the root. Migrations ship inside the package. | proposed |
| S0-7 | Real-data invariants aren't pytest tests that skip in CI. The local eval runner (step 3) checks them, and the committed summary records the pass rate, which the CI gate enforces. This closes the gap S0-5 would leave, with no deselected tests. | proposed |
| S0-8 | Held-out split: 3 of 10 per language (9 held-out, 21 dev), fixed before annotation and never used for few-shot or prompt tuning. | proposed |

## 2. Configuration

`params.example.yaml` (committed; local values `null`):
- `logging: {level: INFO}`
- `database: {host: localhost, port: 5433, name: job_finder, user: job_finder}`. The password comes only from the env var `JOB_FINDER_DB_PASSWORD`; it is never in YAML.
- `evalsets: {synthetic_dir: evalsets/synthetic, real_dir: data/evalsets/real}`. Relative paths are resolved against the config file's directory. `make init` creates the empty real set from `evalsets/manifest.example.yaml`; `real_dir: null` leaves it out.

Config selection: `--config` → `JOB_FINDER_CONFIG` → `./params.yaml`. `secrets/.env.example` holds `POSTGRES_PASSWORD=` for compose (`--env-file secrets/.env`).

## 3. Workstreams

Each workstream ends at a commit boundary: run the checks, stage that unit's files, suggest a message, wait for the user to commit.

### WS0 — Bookkeeping and git init (S)
- `git init -b main`. Copy this plan to `docs/step0_foundations_implementation_plan.md`. Add a docs index of authoritative vs closed docs (kept private in `docs/local/`, like the review, the stray-data log and `CLAUDE.md`).
- `CLAUDE.md` overrides (dated 2026-12-09): 7. `docs/` committed. 8. Public repo: real postings, labels and their recordings stay in `data/evalsets/real/`; override 3 applies to recordings on synthetic postings. 9. SQLAlchemy 2 + Alembic.
- Brief: §9 "Recommended stack" adds SQLAlchemy 2 + Alembic; §10 gets rows for S0-1…S0-5.
- Memory: save S0-1…S0-5 (plus why) and update `ci-no-deselected-gaps` with S0-7.
- **Commit 1:** existing docs + plan + CLAUDE.md.

### WS1 — Repo scaffold (M)
Files:
- `pyproject.toml`: deps `pydantic>=2,<3`, `pyyaml>=6,<7`, `sqlalchemy>=2,<3`, `alembic>=1.13,<2`, `psycopg[binary]>=3.2,<4`; extra `dev` = ruff, mypy, pytest, pytest-cov, types-PyYAML. Ruff (88, E/W/F/I/B/C4, first-party `job_finder`), mypy on `src/job_finder`, pytest markers (`unit`, `integration`, `functional`, `db`, `live_ollama`), coverage `source = ["src/job_finder"]`, branch.
- `constraints.txt` (`make lock`), `Makefile` (init, lint, test, lock, up/down, db-migrate, db-revision, evalset-check, check-config, check-env, clean), `.gitignore` (class header per repo-and-tooling.md), `LICENSE` (MIT; ask the user for the copyright-holder name), `README.md` skeleton per doc-templates.md.
- `src/job_finder/`: `__main__.py`, `cli.py` (argparse, global `--config`, subcommands added per workstream), `config/loader.py` (the only YAML reader) + `config/models.py`, `common/logsetup.py` (`setup_logging`, `LOG_FORMAT`, `logs/job_finder.log` resolved from module path, idempotent).
- `tests/conftest.py`: layer markers by directory; autouse `_isolated_cwd`, `_clean_env` (removes `JOB_FINDER_*` except the test-DB URL, which is read in `pytest_configure`), `_no_project_log_pollution`, and session `_no_writes_into_repo` (`_TOOL_ARTIFACT_DIRS` starts empty); `repo_root`, `sample_config` fixtures.
- Tests: `tests/unit/config/test_loader.py`, `tests/unit/common/test_logsetup.py`, `tests/unit/test_cli.py`, and a template-invariant test for `params.example.yaml`.
- `.github/workflows/ci.yml`, job `lint-and-test` (push to main + PRs): setup-python 3.14 with pip cache keyed on pyproject + constraints → `pip install -e ".[dev]" -c constraints.txt` → `pip freeze` → `make init` → ruff → mypy → pytest `--cov-fail-under=80`. `TODO:` lines for the CPU-Ollama job (step 1) and the eval gate (step 3).
- **Done when:** `make lint` and `make test` are green locally; the CI-parity copy is green.

### WS2 — Postgres, SQLAlchemy, Alembic (M)
- `docker-compose.yml`: service `db`, image `pgvector/pgvector:1.0.0-pg18` (verified 2026-12-09; pg19 exists but is new; CI uses the same tag, checked by a unit test), published on `127.0.0.1:5433`, named volume, `pg_isready` healthcheck. Clients use `127.0.0.1`, not `localhost`: on Windows `localhost` tries IPv6 first and each connection waits ~2 s.
- `src/job_finder/db/engine.py`: build the URL from `DatabaseConfig` + `JOB_FINDER_DB_PASSWORD`. A missing password is a hard error that names the fix.
- `src/job_finder/db/base.py`: `DeclarativeBase` with a naming convention for constraints (stable autogenerate names).
- `src/job_finder/db/migrations/` (`env.py`, `script.py.mako`, `versions/`). The first revision creates the `vector` extension.
- `src/job_finder/db/main.py` + CLI: `db migrate [--revision head]`, `db revision -m MSG --autogenerate`, `db check` (Alembic's "no pending model changes").
- Test DB fixture (`tests/conftest.py`): session-scoped. It creates `job_finder_test_<random>` from `JOB_FINDER_TEST_DATABASE_URL`, runs `upgrade head`, yields an engine, then `DROP DATABASE … WITH (FORCE)`. Each test runs in a transaction rolled back by a savepoint. Tests that use the fixture get the `db` marker automatically (`item.fixturenames`). When the DB is unreachable: **fail if `CI` is set**, otherwise skip with "Postgres unreachable at …; run `make up`".
- Tests: `tests/integration/db/test_migrations.py` (upgrade → downgrade base → upgrade round trip; `db check` clean; `vector` extension present), `tests/unit/db/test_engine.py` (URL building, missing-password error).
- CI: add a `services: postgres` block (same image, health options) and `JOB_FINDER_TEST_DATABASE_URL`; add a `docker compose config -q` step with a stubbed `secrets/.env`.
- **Done when:** `db`-marked tests pass locally against Docker and in CI. Locally, with Docker stopped, they skip with the message; with `CI=1` they fail.

### WS3 — Eval-set format and collection (M; the user's manual collection runs alongside)
- Layout (identical for both sets): `<dir>/manifest.yaml` + `<dir>/raw/<id>.html|txt`.
  - Committed: `evalsets/synthetic/`, with 3 fictional postings per language, drafted then reviewed by the user, modelled on real patterns without copying.
  - Local: `data/evalsets/real/`. **No backup in git**, so the user backs it up (run book).
- Manifest entry (pydantic, `extra="forbid"`): `id` (`pl-007`, stable, never reused), `language` (pl/en/de, human label), `source`, `url`, `captured_at`, `raw_file`, `sha256`, `split` (`dev`/`heldout`), `tags` (coverage), optional `variant_of` (same job in another language). The manifest has a `version` field. The eval-set version that runs record is a content hash of the manifest plus the raw files.
- `src/job_finder/evalset/manifest.py` + `main.py`; CLI `evalset check [--set synthetic|real]`. It checks that files exist, hashes match, ids are unique and languages are valid. It reports counts per language and split, and fails if a language has fewer than 3 held-out postings in a set marked `complete: true`.
- `docs/evalset_guide.md`: how to capture (save the HTML or copy the main text, plus URL and date), the held-out rule (S0-8), and the coverage checklist per language: on-site/hybrid/remote; remote with a country limit; salary forms (PL monthly gross UoP, B2B net hourly/daily, DE yearly EUR, none); explicit language level ("Deutsch C1"); seniority spread; sources (ATS API, Adzuna, PL board, DE board); one mixed PL+EN text; one same-job pair in two languages; one long or boilerplate-heavy posting.
- Tests: `tests/unit/evalset/test_manifest.py` (valid/invalid manifests, hash mismatch, held-out rule), and a functional test that runs `evalset check` on the committed synthetic set.
- **Done when:** the synthetic set passes in CI. The user can start collecting.
- **As built (2026-12-09):**
  - The targets are in the manifest (`targets: {per_language, heldout_per_language}`): 10/3 for the real set, 3/1 for the synthetic set. A `complete` set fails the check if they aren't met.
  - The coverage checklist is a fixed tag vocabulary (`CHECKLIST_TAGS`). The check lists the tags not covered yet; that is a report, not a failure.
  - The eval-set version is a sha256 of the validated manifest's content. The manifest pins each raw file's sha256, so the version covers the files too.
  - Extra rules: the manifest's `synthetic` flag must match the set it is configured as; synthetic postings have source `synthetic` and no URL, real ones need a URL; variant pairs share a split; unlisted files in `raw/` are errors.
  - `.gitattributes` marks `evalsets/**/raw/**` as `-text`, so git never changes the bytes that the hashes pin.

### WS4 — Master-profile design session (M; a conversation, the output is a doc)
- Pre-work:
  - ESCO spike: the user downloads the ESCO skills CSV (EN/PL/DE). Claude checks coverage for ~40 tech skills from the user's real CV, which is read locally and not committed. Results go in a coverage table.
  - Map the JSON Resume and RenderCV fields.
- Agenda (brief §6.3 questions, plus):
  - ID scheme: short readable IDs help small models with enum schemas.
  - How "never reuse an ID" is enforced (retire, don't delete).
  - Item kinds and skill granularity.
  - Evidence strength: explicit or derived.
  - `skill_relation` edge types; whether ESCO URIs are adopted.
  - Language variants and their review status.
  - Authoring flow (YAML import/export round trip vs CLI vs UI).
  - Backup of the real profile (`pg_dump` / export, local only).
  - How the relation graph is evaluated.
- Output: `docs/profile_model.md` with the decisions table, an ER diagram (mermaid), table definitions, the authoring flow and open items. The user approves it. **Commit.**

### WS5 — Profile schema and synthetic persona (M)
- `src/job_finder/db/models/profile.py` (tables per `profile_model.md`; starting sketch: `role`, `item`, `item_text`, `skill`, `item_skill`, `skill_relation`), plus an Alembic revision (autogenerated, reviewed).
- Synthetic persona (fictional, EN source + PL/DE variants, ~3 roles, ~15 items, ~25 skills, relations) in the authoring format the session chose, at `tests/fixtures/profile/synthetic_persona.*`, committed.
- CLI `profile import PATH` / `profile export PATH` (round trip), validated with pydantic at the boundary.
- Tests: DB integration (constraints: unique IDs, no orphan `item_skill` rows, retired IDs rejected on reuse, a recursive-CTE skill-relation query), an import → export round-trip equality test, and contract tests.
- **Done when:** the synthetic persona imports into a fresh DB in CI and round-trips.

## 4. Dependencies between workstreams

WS0 → WS1 → WS2 → WS5. WS3 needs only WS1. WS4 can start any time (pre-work right away) but must finish before WS5. The user's collection runs from WS3 until the step ends.

## 5. Run book (for the user)

- `~/.wslconfig`: `[wsl2]` + `memory=4GB`, then `wsl --shutdown`.
- Create the venv on 3.14: `py -3.14 -m venv .venv`.
- Set `JOB_FINDER_DB_PASSWORD` as a user env var, matching `POSTGRES_PASSWORD` in `secrets/.env`.
- Before the first push to the public repo:
  - set `git config user.email` to the GitHub noreply address;
  - check that `docs/` has no personal details (home city, contact data);
  - enable secret scanning and push protection.
- Back up `data/evalsets/real/` outside the repo.

## 6. Verification

- Per workstream: `make lint` (ruff + mypy on `src/job_finder tests scripts`), `make test` with coverage ≥ 80%, and `git status --untracked-files=all` showing no stray files.
- WS2: run with Docker up (db tests pass), Docker down (clean skip message) and `CI=1` with Docker down (hard failure).
- CI parity: `git ls-files -co --exclude-standard` copied to the scratchpad, then `make init && make test` there.
- After the first push: GitHub Actions is green, including the Postgres service tests.

## 7. Execution order

1. WS0 (commit 1).
2. WS1 (commit 2).
3. WS2 (commit 3).
4. WS3 (commit 4); the user starts collecting.
5. WS4 pre-work and session (commit 5).
6. WS5 (commit 6).
7. The checkpoint, then close this plan.

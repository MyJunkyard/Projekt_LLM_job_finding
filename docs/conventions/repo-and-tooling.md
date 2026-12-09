# Repository layout and tooling

## Layout

```
<repo>/
├── <pkg>/                  # the package (was `src/`), role-based subpackages
│   ├── __main__.py         # `python -m <pkg> <command>` → cli.main()
│   ├── cli.py              # argparse, one subcommand per stage, global --config
│   ├── config/             # loader.py (the only YAML reader) + models.py (pydantic)
│   ├── common/             # shared single-source-of-truth modules (logsetup, schema, splits, ...)
│   └── <stage>/main.py     # one subpackage per stage, each with a main()
├── tests/                  # see testing.md
├── scripts/                # standalone helper scripts (may print)
├── docs/                   # plans, policies, research (see doc-templates.md)
├── configs/                # local experiment configs (+ committed *.example.yaml)
├── secrets/                # local only (+ committed .env.example)
├── params.example.yaml     # committed config template
├── pyproject.toml
├── constraints.txt         # exact pins CI installs (`make lock`)
├── Makefile
├── Dockerfile*, docker-compose.yml
└── README.md
```

- One CLI entry point: `python -m <pkg> [--config PATH] <command>`. The
  Makefile, Docker and any orchestrator call the same commands.
- Always run from the repo root.

## pyproject.toml

- The single source of truth for metadata, dependencies and tool config,
  with a header comment explaining the dependency split.
- Runtime dependencies get **loose ranges with major caps**
  (`pandas>=3.0,<4`). Exact versions live in `constraints.txt`.
- Optional extras: `dev` (ruff, mypy, pytest, pytest-cov, httpx) plus one
  extra per heavy optional stack (e.g. `models`, `deep`).
- Install: `pip install -e ".[dev,<extras>]" -c constraints.txt`.
- Sections: `[tool.ruff]`, `[tool.ruff.lint]`, `[tool.mypy]`,
  `[tool.pytest.ini_options]`, `[tool.coverage.*]` (see
  [code-style.md](code-style.md) and [testing.md](testing.md)).

## Makefile

- The header comment states the prerequisites (GNU Make on Windows:
  `choco install make` / `scoop install make`).
- `.PHONY` lists every target. Targets: `init`, one per pipeline stage,
  `all`, `test`, `lint` (`ruff check <pkg>/ tests/ scripts/` + `mypy`),
  `lock`, `up` / `down` / `rebuild*` for Docker, `clean*`.
- Preflight targets (`check-config`, `check-env`) fail early with an
  actionable message.
- Optional variables pass through with `$(if $(VAR),--flag $(VAR))`.
- **Keep each shell `if ...; then ...; fi` on one line.** GNU Make on
  Windows mangles backslash-continued shell recipes.
- `make lock` snapshots the venv with all extras into `constraints.txt`
  (`pip freeze --exclude-editable`, with a two-line header comment). Run it
  after upgrading a package, once the suite passes.

## CI (GitHub Actions)

- Trigger on push to main/master and on every PR.
- **Job `lint-and-test`**: set up Python (pip cache keyed on `pyproject.toml`
  and `constraints.txt`) → install with all extras and constraints (CPU
  wheels for torch) → `pip freeze` → `make init` → `ruff check` → `mypy` →
  `pytest --cov-fail-under=80`.
- **Job `docker`** (runs in parallel): stub the gitignored secrets and
  config, `docker compose config -q`, build every image.
- Leave a `TODO:` in the workflow for images or jobs planned but not yet
  built.

## Git-ignore policy

One rule: **commit what you author, ignore what you generate.** Provenance
travels with its artifact, in the artifact's store of record. Write this
rule, with the classes below, as the `.gitignore` header.

| Class | Status | Examples |
|---|---|---|
| 1. Authored source | committed | package, tests, `.github/`, pyproject, Makefile, Dockerfiles, README |
| 2. Bootstrap templates | committed | `params.example.yaml`, `secrets/.env.example`, `*.gitkeep`, `*.example` files |
| 3. Generated output | ignored | `data/**` (including manifests), `models/`, `reports/`, `logs/`, tracking stores, filled lab notebooks |
| 4. Secrets / local env | ignored | `secrets/*`, `.env`, `/params.yaml`, venvs, caches, IDE files, backups |
| 5. Local knowledge base | ignored by user decision | `docs/` |

- To keep a placeholder inside an ignored folder, ignore the *contents*, not
  the directory: `data/**` + `!data/**/` + `!data/**/.gitkeep`;
  `secrets/*` + `!secrets/.env.example`. Git can't re-include a file under an
  ignored directory.
- Mutable output means local: anything a `make <stage>` run rewrites is
  churn in git.
- `.gitignore` is not a fix for tools that write where they shouldn't (see
  [working-agreements.md](working-agreements.md)).

## Environment (the user's machine)

- Windows 10. PowerShell is primary, and Git Bash is available. Use the
  right syntax for each.
- Use a `.venv` in the repo on the project's Python. Keep CI, Docker and
  `requires-python` on the same minor version.
- Docker Compose takes `--env-file secrets/.env`.

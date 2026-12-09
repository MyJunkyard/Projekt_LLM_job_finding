# Project conventions: index

These files hold the conventions carried over from an earlier Python project
(an MLOps pipeline). They apply to any new Python project unless that
project's own `CLAUDE.md` says otherwise. Where a rule came from a direct
user instruction, it is marked **(user rule)**. Treat those as binding.

| File | Covers |
|---|---|
| [working-agreements.md](working-agreements.md) | How to work with the user: commits, plans, reporting, stray files, subagents |
| [code-style.md](code-style.md) | Formatting, naming, type hints, docstrings, comments, TODOs |
| [logging.md](logging.md) | Logger setup, levels, message syntax, testing logs |
| [contracts-and-config.md](contracts-and-config.md) | Validation tiers, data contracts, config handling, errors and fallbacks |
| [testing.md](testing.md) | Test layout, markers, hermetic fixtures, coverage, mocking |
| [repo-and-tooling.md](repo-and-tooling.md) | Package layout, pyproject, Makefile, CI, dependency lock, git-ignore policy |
| [doc-templates.md](doc-templates.md) | Templates: implementation plan, policy doc, README, lab notebook, test plan |

## Adopting these in a new repo

1. Copy this folder to `docs/conventions/` in the new repo.
2. Add this line to the new repo's `CLAUDE.md` so every session loads the index:

   ```markdown
   Follow the conventions in @docs/conventions/README.md. Read the topic
   file before working in that area (e.g. testing.md before writing tests).
   ```

3. Replace the placeholders as you go: `<pkg>` is the top-level package
   (`src` in the earlier project), `<app>` is the project or log name.
4. If the new project overrides a rule, write the override in `CLAUDE.md`.
   Don't edit the rule here silently.

## The ten rules that matter most

1. Never commit, amend or push unless the user says so at that moment. **(user rule)**
2. Commit messages are short: an imperative title plus at most 1–2 lines. **(user rule)**
3. Docstrings use Google style and describe the current code only. No history, no plan IDs. **(user rule)**
4. No `print` in library code. Each module gets a named logger, with lazy `%` formatting.
5. Validate with pydantic at system boundaries. Inside the code, use precise type hints and document the data contracts.
6. A missing required input is a hard error that names the fix. Never fall back silently.
7. Tests are hermetic. Each one runs in `tmp_path`, with no real config, data or network. Branch coverage must be ≥ 80%.
8. Nothing a run produces may land in the repo root. Fix it at the source, not with `.gitignore`. **(user rule)**
9. Commit what you author and ignore what you generate. Config is split into a committed template and a local copy.
10. The README is an introduction. Results go elsewhere. **(user rule)**

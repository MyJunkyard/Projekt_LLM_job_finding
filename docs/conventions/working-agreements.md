# Working agreements

How to collaborate with this user. The items marked **(user rule)** were
stated directly and are binding.

## Git

- **No auto-commit. (user rule)** Never commit, amend or push on your own
  initiative. An approved plan that says "one commit per phase" is not an
  instruction to commit. Finish the work, run the checks, summarise the
  changed files and stop. Don't ask "shall I commit?" after every step;
  just say the changes are uncommitted.
- **Multi-commit plans. (user rule)** Stop at every commit boundary:
  1. Run the checks (lint, type check, tests).
  2. `git add` only that unit's files.
  3. Report what is staged and suggest a commit message.
  4. Wait. The user commits. Don't start the next unit until they say so.
- **Short commit messages. (user rule)** An imperative title, then at most
  1–2 short body lines covering the main change and any behaviour change the
  user must know about. Don't list every change; details go in your report.
  Example: `Rolling train/val/test split` /
  `Drift monitoring (monitor command, out-of-range gate); Python 3.14`.
- Branch first if you are asked to commit on the default branch and the
  project uses PRs.

## Plans and decisions

- Bigger work starts with a written implementation plan in `docs/` (see
  [doc-templates.md](doc-templates.md)). Wait for the user to approve it.
- Once the user approves a decision, it is binding. Record it in the plan,
  and in memory if it will matter in later sessions. Don't reopen it unless
  new evidence breaks it. If that happens, say so explicitly.
- When there are options, recommend one and give the reason. Don't present
  an unranked survey.
- Ground domain rules in real constraints. **(user rule)** Don't add a
  validation limit, range check or "plausible band" unless the real-world
  quantity is truly bounded and the bound is fixed. If a check would be
  useful but can't be grounded, leave a `TODO:` at the call site.

## Reporting

- Report outcomes as they are. If tests fail, show the failing output. If
  you skipped a step, say so. If something is done and verified, say it
  plainly.
- After a change, list the changed files with `file:line` links and the
  check results (e.g. `ruff ✓, mypy ✓, pytest 1150 passed`).

## No stray artifacts (user rule)

Nothing you run (tests, live checks, libraries' default outputs) may leave
files or folders in the project root or in tracked folders.

- Prevent the write at its source. Turn the library's file writing off in
  code (e.g. CatBoost `allow_writing_files=False`, Lightning `logger=False`),
  or point it at a temp dir or the scratchpad.
- **Don't** hide such output with a `.gitignore` entry. The user rejected
  that fix.
- Put scratch outputs (tracking stores, logs, throwaway configs, CI-parity
  copies) in the session scratchpad.
- After any live run, check `git status --untracked-files=all` and clean up.
- The test suite has a session guard that fails on writes into the repo (see
  [testing.md](testing.md)). When a new library could write a default
  folder, add that folder to the guard.

## Secrets

- Never read, quote, log or commit secret files (`secrets/*`, `.env`, token
  files). Log that a secret is present, never its value.
- Each secret has exactly one source: an env var locally, or a `*_FILE` path
  (Docker secret) in containers. Never auto-load a secret file in local
  tooling.
- If you find a key in an unexpected place (e.g. a stray `.txt` in `docs/`),
  warn the user and suggest moving it to `secrets/`.

## Subagents

- When spawning an `Explore` subagent, pass `model: "haiku"`. Explore does
  read-only search, and on the inherited Opus model it once took 22% of
  usage. Use `"sonnet"` only when the task needs judgment beyond locating
  code.
- Don't spawn subagents unless the user asks or the task really needs a
  broad search.

## Memory

- Save binding user decisions and feedback, with the reason, to memory as
  soon as they are made. Convert relative dates to absolute ones.
- Don't save what the repo already records (code structure, git history).

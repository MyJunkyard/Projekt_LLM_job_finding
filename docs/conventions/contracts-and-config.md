# Contracts and configuration

Every function boundary states what it accepts and what it returns.
Boundaries between stages and with the outside world are validated.
Implicit contracts fail late, silently, or with an opaque `KeyError` deep
inside a run.

## The three tiers

### Tier A: external boundaries use pydantic (validated at runtime)

Where data crosses a process or system boundary, bad input must fail fast
with an actionable error:

- **Configuration.** The YAML loads into a typed `pydantic.BaseModel` tree
  in exactly one place (`<pkg>/config/loader.py`). Validation happens at load
  time, so a malformed config fails before any stage runs.
  `FileNotFoundError` and `yaml.YAMLError` propagate unchanged; schema
  problems raise `pydantic.ValidationError`. Use cross-field validators for
  rules that span sections.
- **HTTP APIs.** Request and response schemas are pydantic models. Invalid
  input returns 422, a missing model or resource 503, and an unsupported mode
  400.

### Tier B: internal dataflow uses precise typing and normalisation

Don't put runtime validation frameworks inside the pipeline: they add
overhead and fight numpy, pandas and sklearn. Instead:

1. Normalise array-likes on entry (`np.asarray(x, dtype=float)`).
2. Use precise type hints. Dict params list their required keys in the
   docstring; tuple returns name their elements.
3. Docstrings state the data contract: columns, dtypes, tz awareness,
   ordering, shapes, added columns, and in-place mutation.
4. DataFrame schemas at stage boundaries are written down in one table, in
   `docs/contracts.md`. Whenever that table changes, update the producer and
   consumer docstrings in the same commit.

### Tier C: enforcement

- ruff and mypy in `make lint` and CI.
- **Contract tests** (`tests/unit/test_contracts.py`) assert the documented
  schema at every stage boundary, so the table is executable.

## Errors and fallbacks

- **A missing required artifact is a hard error, never a fallback.** The
  message names the command that fixes it, e.g.
  `"superset not found at …; run make featurise"`.
- If a fallback is legitimate (an optional feature, degraded service), log a
  `WARNING` that says what was skipped and why.
- Stale derived artifacts (a hash mismatch against the config) get a loud
  `WARNING`, not a silent rebuild.
- Synthetic or fake data needs an explicit opt-in flag
  (`allow_synthetic: true`). It is never used automatically when a key is
  missing.

## Configuration files

- **Committed template, local copy.** `params.example.yaml` is committed. It
  holds the defaults, and machine-local values are `null`. It never
  references gitignored paths. `params.yaml` is local and gitignored; `make
  init` creates it from the template and never overwrites an existing one.
- Default changes go into the template first, then get mirrored into the
  local copy.
- The template's header comment lists the local values the user must fill in.
- Choose the active config like this: an explicit `--config PATH` wins, then
  a `<APP>_CONFIG` env var (the CLI exports it so subprocesses inherit it),
  then `params.yaml` in the CWD. Experiment configs (`configs/*.yaml`, local)
  run with `--config` and are never copied over `params.yaml`.
- Make targets preflight with `check-config` and fail early with a hint to
  run `make init`.
- Containers bake the template into the image. Compose bind-mounts the local
  file.
- A test of the template checks **invariants only** (it loads, required
  sections exist, local values are null), never volatile literal values.

## Provenance

- Each run records what produced it: a hash of the config, the git commit,
  and the hashes of its input data or manifests, stored with the run in its
  store of record (e.g. the experiment tracker), not committed to git.
- Generated artifacts carry a manifest (source, sha256, date range, row
  count, created-at, git commit) and a staleness key. The staleness key is a
  hash of exactly the config that determines the artifact's content, plus a
  `SEMANTICS_VERSION` constant that you bump whenever code changes the
  meaning of existing output.
- Reserved run tags written by the pipeline are rejected if a user config
  tries to set them.

## Time and data hygiene (for time-series work)

- Timestamps are tz-aware UTC internally. Local-calendar concepts (delivery
  date, slot) are explicit derived columns.
- Splits are chronological, date-based and half-open, owned by one module.
  A timestamp always lands in the same split, whatever columns are selected.
- No-leakage rule: every feature is what is known at its forecast origin. A
  test that corrupts the future must show that the features don't change.

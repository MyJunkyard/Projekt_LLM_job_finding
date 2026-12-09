# Code style

The baseline is the [Google Python Style Guide](https://google.github.io/styleguide/pyguide.html).
Ruff and mypy enforce what they can. The rest is checked in review.

## Formatting and lint

- Ruff, line length **88**, `target-version` set to the project's Python.
  Rule set: `E, W, F, I, B, C4`. isort has `known-first-party = ["<pkg>"]`.
- mypy runs over the package (`files = ["<pkg>"]`, `ignore_missing_imports = true`).
- Run both on `<pkg>/ tests/ scripts/` before you report work as done
  (`make lint`).

## Naming

- No single-letter names, except loop indices `i/j/k`, `e` for an exception,
  `f` for a file handle, and the ML conventions `X` / `y`.
- Use descriptive names that say what a value is (`train_end`, `feature_cols`,
  `n_rows`), not how it was computed.
- Private helpers start with `_`. Module-level constants are `UPPER_SNAKE`.
  Give a constant a `#:` comment when it is part of the module's interface.
- Named tuples or dataclasses beat positional tuples once a return value has
  more than two parts.

## Type hints

- Hint every public function. Use precise types: `dict[str, float]`, not
  bare `dict`; `X | None`, not `Optional`; `collections.abc` for
  `Mapping` / `Sequence`.
- Array inputs: `np.typing.ArrayLike` in, `np.ndarray` out. Normalise on
  entry (`x = np.asarray(x, dtype=float)`).
- Pass the narrowest config sub-model a function needs, not the whole config.

## Docstrings (user rule)

Use Google style, and describe what the code does **now**.

```python
def split_ids_for_dates(dates: pd.Series, data: DataConfig) -> np.ndarray:
    """Return the split id of every local delivery date.

    Args:
        dates: Tz-naive local delivery dates.
        data: ``DataConfig`` with resolved split boundaries.

    Returns:
        Integer array aligned with ``dates``: 0 train, 1 val, 2 test, and 3
        for dates after ``data.test_end``.

    Raises:
        ValueError: If the boundaries are not resolved.
    """
```

- A one-line summary in the imperative or descriptive mood, ending with a
  period. Then `Args:` / `Returns:` (or `Yields:`) / `Raises:` as needed.
- **Module docstrings** open with `"""<pkg_sub>/<module>.py — One-line purpose.`,
  followed by a few paragraphs: what the module owns, its single source of
  truth, and how it fits the pipeline. Cross-reference with `:func:` and
  `:data:`.
- **State the data contract.** For DataFrames: required columns, dtypes, tz
  awareness, ordering, and the columns the function adds. For arrays: shape
  (`(n_samples, n_features)`). For dict params: the required keys. If the
  function mutates its input, say "mutated in place and returned".
- **No history. (user rule)** Never write "previously…", "the old code…",
  "rewritten after the bug fix…", "moved from…", "review point N", or
  workstream or decision IDs (WS3, D4-c, §4.x) in source or test docstrings
  and comments. History belongs in commit messages and in `docs/` plans.
  Plan IDs especially: `docs/` may be gitignored, so those IDs point at
  nothing.
- You may reference real, current docs (`docs/contracts.md §6`).
- Test classes and test methods may omit docstrings. When a test method has
  one, it starts with `Positive:` or `Negative:` (see [testing.md](testing.md)).
- Check with:

  ```bash
  ruff check --select D --ignore D101,D102,D103,D107 \
    --config 'lint.pydocstyle.convention="google"' <pkg>/ tests/ scripts/
  ```

## Comments

- Comments explain *why*, never *what changed*. The same no-history rule
  applies.
- Mark deferred work as `TODO: <Milestone> - <what>`, for example
  `TODO: Stage 5 - serve them with history context (docs/plan.md)` or
  `TODO: Data validation - cross-check against an independent source`.
  This is the only place where a milestone name may appear in code.
- A runtime error message pinned by a test may keep a marker it needs. Keep
  such cases rare.

## General code rules

- `print` is banned in library code. Use logging (see [logging.md](logging.md)).
  Scripts' CLI output may print.
- Each policy has one source of truth (one module owns splits, one owns
  schema reading, and so on). Other modules import it and never
  re-implement it.
- Duck typing is allowed only as a capability probe for an optional feature
  of a third-party object (`hasattr(model, "feature_importances_")`). Never
  probe to decide how to interpret a required input. Normalise it, or
  provide separate typed entry points.
- Pipeline order lives in the CLI and the Makefile, not in the directory
  tree.

# Logging policy

Applies to every module in the package. A deviation is a code-review finding.

## Rules

1. **`print()` is banned in `<pkg>/`.** All operational output goes through
   `logging`, so it can be filtered, redirected, timestamped and tested with
   `caplog`.
2. **One logger per module, with an explicit name.** Don't use `__name__`.
   Under `python -m <pkg> ...` or uvicorn, it can be `"__main__"`, which falls
   outside the configured package logger and silently loses records.

   ```python
   import logging

   MODULE_LOGGER_NAME = "<pkg>.<subpkg>.<module>"
   logger = logging.getLogger(MODULE_LOGGER_NAME)
   ```

3. **Configure once per process**, right after loading config in each entry
   point: `setup_logging(cfg.logging, logger_name="<pkg>.<subpkg>")`.
   `setup_logging` lives in `<pkg>/common/logsetup.py`. It:
   - attaches a console handler (stderr) and a file handler
     (`logs/<app>.log` at the project root, resolved from the module path,
     not the CWD) to the **package** logger. It never touches the root
     logger, so third-party libraries keep their own logging;
   - uses one shared `LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"`;
   - falls back to `INFO` if the logging config section is missing;
   - is idempotent: repeat calls adjust the level and never duplicate
     handlers;
   - leaves `propagate` alone, so `caplog` works.

   Never call `logging.basicConfig`.
4. **Use lazy `%` formatting**, never f-strings, in log calls:
   `logger.info("Loaded %s rows from %s", f"{n:,}", path)`. The one exception
   is pre-formatting large integers with thousands separators, which are
   passed as a `%s` argument.
5. **Never log secrets.** Log that a secret is present, never its value.
6. Multiprocessing: each child process calls `setup_logging` itself.

## Levels

| Level | Use for |
|---|---|
| `DEBUG` | Internals for diagnosis: config dumps, shapes, column lists, URIs |
| `INFO` | The story of one run: stage markers, rows loaded, files written, metrics |
| `WARNING` | Degraded but continuing: data gaps, fallbacks, skipped optional steps. **It must be actionable**: what, how many, what happens next |
| `ERROR` | The operation failed and the run aborts |
| `CRITICAL` | Reserved; not expected |

- **Log before raising.** Write a short `logger.error(...)` summary, then
  raise with the full actionable detail. In an `except` that aborts, use
  `logger.exception(...)`.
- Don't log and raise the same detail twice. The log line is the summary;
  the exception is what the caller sees.

## Message syntax

- Lowercase start (except proper nouns and stage names), no trailing period,
  no ASCII banners (`=== ... ===`).
- Stage markers: `Stage: <name>` at the start of each entry point, and
  `<Name> complete` at the end.
- Each message says what happened, with concrete quantities: counts, paths,
  names, units. Write `Saved data/raw/prices.csv`, not `Saved data`.
- Log one metric per line: `logger.info("Validation %s: %.4f", name, value)`.
- Use typed placeholders where useful: `%d`, `%.4f`, `%s`.

## Testing log output

- Use `caplog`, scoped to the emitting module logger:

  ```python
  with caplog.at_level(logging.INFO, logger="<pkg>.ingestion.manifest"):
      save_raw_data(df, str(out))
  assert "SHA256" in caplog.text
  ```

- Use `caplog.records[i].getMessage()` when the formatted value matters.
- An autouse fixture redirects the default log file to `tmp_path` and
  detaches existing `FileHandler`s from the package loggers for each test, so
  test runs never pollute the project log (see [testing.md](testing.md)).

## New-module checklist

- [ ] `MODULE_LOGGER_NAME` + `logger = logging.getLogger(MODULE_LOGGER_NAME)`
- [ ] Entry point calls `setup_logging(..., logger_name="<pkg>.<subpkg>")` right after loading config
- [ ] No `print`, no f-string log arguments (except `f"{n:,}"`), no banners
- [ ] Levels follow the table above; warnings are actionable
- [ ] `Stage: <name>` / `<Name> complete` markers

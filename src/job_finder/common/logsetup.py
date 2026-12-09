"""job_finder/common/logsetup.py — Configure the package logger once per process.

Every entry point calls :func:`setup_logging` right after loading its config.
It attaches a console handler (stderr) and a file handler to the package
logger, never to the root logger, so third-party libraries keep their own
logging. The function is idempotent: a repeat call only adjusts the level and
never duplicates handlers. ``propagate`` is left alone, so pytest's ``caplog``
still sees the records.

The default log file is :data:`DEFAULT_LOG_FILE`, resolved from this module's
path rather than the working directory, so every command writes to the same
file wherever it runs from.
"""

import logging
import sys
from pathlib import Path

from job_finder.config.models import LoggingConfig

MODULE_LOGGER_NAME = "job_finder.common.logsetup"
logger = logging.getLogger(MODULE_LOGGER_NAME)

#: Name of the package logger that owns the handlers.
PACKAGE_LOGGER_NAME = "job_finder"
#: Format shared by every handler.
LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
#: Default log file: ``logs/job_finder.log`` at the repository root.
DEFAULT_LOG_FILE = Path(__file__).resolve().parents[3] / "logs" / "job_finder.log"

# Marks handlers created here, so repeat calls and test fixtures can find them.
_HANDLER_MARK = "_job_finder_handler"


def setup_logging(
    config: LoggingConfig | None,
    logger_name: str = PACKAGE_LOGGER_NAME,
    log_file: Path | None = None,
) -> logging.Logger:
    """Attach console and file handlers to a package logger, once.

    Args:
        config: The ``logging`` config section. ``None`` means level ``INFO``.
        logger_name: Logger that receives the handlers. Defaults to the
            package logger, which covers every module logger below it.
        log_file: File for the file handler. Defaults to
            :data:`DEFAULT_LOG_FILE`, read at call time. Its directory is
            created if missing.

    Returns:
        The configured logger.
    """
    level = config.level if config is not None else "INFO"
    target = logging.getLogger(logger_name)
    target.setLevel(level)

    if any(getattr(handler, _HANDLER_MARK, False) for handler in target.handlers):
        logger.debug("Logging already configured for %s, level set to %s",
                     logger_name, level)
        return target

    formatter = logging.Formatter(LOG_FORMAT)
    file_path = log_file if log_file is not None else DEFAULT_LOG_FILE
    file_path.parent.mkdir(parents=True, exist_ok=True)

    console = logging.StreamHandler(sys.stderr)
    file_handler = logging.FileHandler(file_path, encoding="utf-8")
    for handler in (console, file_handler):
        handler.setFormatter(formatter)
        setattr(handler, _HANDLER_MARK, True)
        target.addHandler(handler)

    logger.debug("Logging configured for %s at %s, file %s",
                 logger_name, level, file_path)
    return target


def remove_handlers(logger_name: str = PACKAGE_LOGGER_NAME) -> None:
    """Detach and close the handlers :func:`setup_logging` attached.

    Closing matters on Windows, where an open log file can't be deleted.

    Args:
        logger_name: Logger to clean up.
    """
    target = logging.getLogger(logger_name)
    for handler in list(target.handlers):
        if getattr(handler, _HANDLER_MARK, False):
            target.removeHandler(handler)
            handler.close()

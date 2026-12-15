"""job_finder/common/logsetup.py — Configure the package logger once per process.

Every entry point calls :func:`setup_logging` right after loading its config.
It attaches a console handler (stderr) and a file handler to the package
logger, never to the root logger, so third-party libraries keep their own
logging. A repeat call adjusts the level, and moves the file handler if the
file changed; it never duplicates handlers. ``propagate`` is left alone, so
pytest's ``caplog`` still sees the records.

The log file is the ``logging.file`` setting, or else
:data:`DEFAULT_LOG_FILE`, resolved from this module's path rather than the
working directory, so every command writes to the same file wherever it runs
from. That default assumes a source checkout; an installed package should set
``logging.file``.
"""

import logging
import os
import sys
from pathlib import Path

from job_finder.config.models import LoggingConfig

MODULE_LOGGER_NAME = "job_finder.common.logsetup"
logger = logging.getLogger(MODULE_LOGGER_NAME)

#: Name of the package logger that owns the handlers.
PACKAGE_LOGGER_NAME = "job_finder"
#: Format shared by every handler.
LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
#: Default log file: ``logs/job_finder.log`` at the repository root of a
#: source checkout (``src/job_finder/common/`` is three levels below it).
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
        config: The ``logging`` config section. ``None`` means level ``INFO``
            and the default file.
        logger_name: Logger that receives the handlers. Defaults to the
            package logger, which covers every module logger below it.
        log_file: File for the file handler; overrides ``config.file``.
            Without either, :data:`DEFAULT_LOG_FILE`, read at call time. Its
            directory is created if missing.

    Returns:
        The configured logger.
    """
    level = config.level if config is not None else "INFO"
    target = logging.getLogger(logger_name)
    target.setLevel(level)
    if log_file is None and config is not None:
        log_file = config.file
    file_path = log_file if log_file is not None else DEFAULT_LOG_FILE

    own = [handler for handler in target.handlers
           if getattr(handler, _HANDLER_MARK, False)]
    if not own:
        _attach(target, logging.StreamHandler(sys.stderr))
    old = next((h for h in own if isinstance(h, logging.FileHandler)), None)
    if old is not None and old.baseFilename == os.path.abspath(file_path):
        logger.debug("Logging already configured for %s, level set to %s",
                     logger_name, level)
        return target
    if old is not None:
        target.removeHandler(old)
        old.close()
    file_path.parent.mkdir(parents=True, exist_ok=True)
    _attach(target, logging.FileHandler(file_path, encoding="utf-8"))
    logger.debug("Logging configured for %s at %s, file %s",
                 logger_name, level, file_path)
    return target


def _attach(target: logging.Logger, handler: logging.Handler) -> None:
    """Give ``handler`` the shared format and mark, and add it to ``target``."""
    handler.setFormatter(logging.Formatter(LOG_FORMAT))
    setattr(handler, _HANDLER_MARK, True)
    target.addHandler(handler)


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

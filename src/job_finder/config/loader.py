"""job_finder/config/loader.py — Choose and load the active configuration file.

This module owns where the configuration comes from; the file is parsed by
:mod:`job_finder.common.yamlio`. The active file is chosen in this order:

1. an explicit path (the CLI's ``--config``);
2. the :data:`CONFIG_ENV_VAR` environment variable;
3. :data:`DEFAULT_CONFIG_NAME` in the current working directory.

:func:`load_config` validates the file into :class:`AppConfig`, so a
malformed config fails before any command runs, and resolves the relative
paths in it against the file's directory. File and YAML errors
propagate unchanged; schema problems raise ``pydantic.ValidationError``. All
of them are in :data:`~job_finder.common.yamlio.LOAD_ERRORS`.
"""

import logging
import os
from pathlib import Path

from job_finder.common.yamlio import load_model
from job_finder.config.models import AppConfig

MODULE_LOGGER_NAME = "job_finder.config.loader"
logger = logging.getLogger(MODULE_LOGGER_NAME)

#: Environment variable that names the active config file.
CONFIG_ENV_VAR = "JOB_FINDER_CONFIG"
#: Config file name looked up in the working directory as the last resort.
DEFAULT_CONFIG_NAME = "params.yaml"


def resolve_config_path(explicit: str | Path | None = None) -> Path:
    """Return the path of the active config file.

    The file is not required to exist; :func:`load_config` checks that.

    Args:
        explicit: Path given on the command line, if any.

    Returns:
        ``explicit`` if given, else the path in :data:`CONFIG_ENV_VAR` if set
        and non-empty, else ``./params.yaml``.
    """
    if explicit is not None:
        return Path(explicit)
    from_env = os.environ.get(CONFIG_ENV_VAR)
    if from_env:
        return Path(from_env)
    return Path(DEFAULT_CONFIG_NAME)


def load_config(path: str | Path) -> AppConfig:
    """Load and validate a YAML config file.

    An empty file is valid and yields the defaults. Relative paths in the
    config are resolved against the directory of ``path``.

    Args:
        path: The config file.

    Returns:
        The validated configuration, with absolute paths.

    Raises:
        FileNotFoundError: If ``path`` does not exist. The message says how to
            create the local config.
        UnreadableFileError: If the file isn't UTF-8 text or can't be read.
        yaml.YAMLError: If the file is not valid YAML.
        pydantic.ValidationError: If the content does not match
            :class:`AppConfig`.
    """
    config_path = Path(path)
    config = load_model(
        config_path,
        AppConfig,
        what="config file",
        hint=f"run `make init` to create {DEFAULT_CONFIG_NAME} from "
        "params.example.yaml, or pass --config PATH",
    )
    logger.debug("Loaded config from %s", config_path)
    return config.resolved(config_path.resolve().parent)

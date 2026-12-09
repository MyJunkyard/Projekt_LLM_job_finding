"""job_finder/config/loader.py — Choose and load the active configuration file.

This is the only module that reads YAML configuration. The active file is
chosen in this order:

1. an explicit path (the CLI's ``--config``);
2. the :data:`CONFIG_ENV_VAR` environment variable;
3. :data:`DEFAULT_CONFIG_NAME` in the current working directory.

:func:`load_config` validates the file into :class:`AppConfig`, so a
malformed config fails before any command runs. ``FileNotFoundError`` and
``yaml.YAMLError`` propagate unchanged; schema problems raise
``pydantic.ValidationError``.
"""

import logging
import os
from pathlib import Path

import yaml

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

    An empty file is valid and yields the defaults.

    Args:
        path: The config file.

    Returns:
        The validated configuration.

    Raises:
        FileNotFoundError: If ``path`` does not exist. The message says how to
            create the local config.
        yaml.YAMLError: If the file is not valid YAML.
        pydantic.ValidationError: If the content does not match
            :class:`AppConfig`.
    """
    config_path = Path(path)
    if not config_path.is_file():
        logger.error("config file not found: %s", config_path)
        raise FileNotFoundError(
            f"config file not found at {config_path}; run `make init` to create "
            f"{DEFAULT_CONFIG_NAME} from params.example.yaml, or pass --config PATH"
        )
    with config_path.open(encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    config = AppConfig.model_validate(raw if raw is not None else {})
    logger.debug("Loaded config from %s", config_path)
    return config

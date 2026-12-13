"""job_finder/config/models.py — Pydantic models of the configuration file.

These models are the single definition of what ``params.yaml`` may contain.
Every model is a :class:`~job_finder.common.models.FrozenModel`, so a typo
in the YAML fails at load time instead of being silently ignored. Each
top-level section gets its own model, so functions can take only the section
they need.
"""

from enum import StrEnum
from pathlib import Path

from pydantic import Field

from job_finder.common.models import FrozenModel


class LogLevel(StrEnum):
    """Log levels accepted in the ``logging.level`` setting."""

    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class LoggingConfig(FrozenModel):
    """The ``logging`` section: package log level."""

    level: LogLevel = LogLevel.INFO


class DatabaseConfig(FrozenModel):
    """The ``database`` section: where the Postgres server is.

    The password is not part of the config. It comes only from the
    environment (see :mod:`job_finder.db.engine`).
    """

    host: str = "127.0.0.1"
    port: int = Field(default=5433, ge=1, le=65535)
    name: str = "job_finder"
    user: str = "job_finder"


class EvalsetsConfig(FrozenModel):
    """The ``evalsets`` section: where the eval sets are.

    Relative paths are resolved against the directory of the config file.
    """

    #: The committed set of fictional postings.
    synthetic_dir: Path = Path("evalsets/synthetic")
    #: The local set of real postings (gitignored); ``None`` to leave it out.
    real_dir: Path | None = Path("data/evalsets/real")


class AppConfig(FrozenModel):
    """The whole configuration file."""

    logging: LoggingConfig = Field(default_factory=LoggingConfig)
    database: DatabaseConfig = Field(default_factory=DatabaseConfig)
    evalsets: EvalsetsConfig = Field(default_factory=EvalsetsConfig)

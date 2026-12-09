"""job_finder/config/models.py — Pydantic models of the configuration file.

These models are the single definition of what ``params.yaml`` may contain.
Every model forbids unknown keys, so a typo in the YAML fails at load time
instead of being silently ignored. Each top-level section gets its own model,
so functions can take only the section they need.
"""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

#: Log levels accepted in the ``logging.level`` setting.
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class LoggingConfig(BaseModel):
    """The ``logging`` section: package log level."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    level: LogLevel = "INFO"


class DatabaseConfig(BaseModel):
    """The ``database`` section: where the Postgres server is.

    The password is not part of the config. It comes only from the
    environment (see :mod:`job_finder.db.engine`).
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    host: str = "127.0.0.1"
    port: int = Field(default=5433, ge=1, le=65535)
    name: str = "job_finder"
    user: str = "job_finder"


class EvalsetsConfig(BaseModel):
    """The ``evalsets`` section: where the eval sets are.

    Relative paths are resolved against the directory of the config file.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    #: The committed set of fictional postings.
    synthetic_dir: Path = Path("evalsets/synthetic")
    #: The local set of real postings (gitignored); ``None`` to leave it out.
    real_dir: Path | None = Path("data/evalsets/real")


class AppConfig(BaseModel):
    """The whole configuration file."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    logging: LoggingConfig = Field(default_factory=LoggingConfig)
    database: DatabaseConfig = Field(default_factory=DatabaseConfig)
    evalsets: EvalsetsConfig = Field(default_factory=EvalsetsConfig)

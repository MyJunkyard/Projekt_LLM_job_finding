"""job_finder/config/models.py — Pydantic models of the configuration file.

These models are the single definition of what ``params.yaml`` may contain.
Every model forbids unknown keys, so a typo in the YAML fails at load time
instead of being silently ignored. Each top-level section gets its own model,
so functions can take only the section they need.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

#: Log levels accepted in the ``logging.level`` setting.
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class LoggingConfig(BaseModel):
    """The ``logging`` section: package log level."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    level: LogLevel = "INFO"


class AppConfig(BaseModel):
    """The whole configuration file."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    logging: LoggingConfig = Field(default_factory=LoggingConfig)

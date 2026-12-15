"""job_finder/config/models.py — Pydantic models of the configuration file.

These models are the single definition of what ``params.yaml`` may contain.
Every model is a :class:`~job_finder.common.models.FrozenModel`, so a typo
in the YAML fails at load time instead of being silently ignored. Each
top-level section gets its own model, so functions can take only the section
they need.

Paths in the file are relative to the file's directory. The sections that
hold paths have a ``resolved(base)`` method, which
:func:`job_finder.config.loader.load_config` applies, so a loaded config
holds paths that don't depend on the working directory.
"""

from enum import StrEnum
from pathlib import Path
from typing import Self

from pydantic import Field

from job_finder.common.models import FrozenModel


class LogLevel(StrEnum):
    """Log levels accepted in the ``logging.level`` setting."""

    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


def _under(base: Path, path: Path) -> Path:
    """Return ``path`` under ``base`` if it is relative; as it is otherwise."""
    return path if path.is_absolute() else base / path


class LoggingConfig(FrozenModel):
    """The ``logging`` section: package log level and log file."""

    level: LogLevel = LogLevel.INFO
    #: The log file; ``None`` means
    #: :data:`job_finder.common.logsetup.DEFAULT_LOG_FILE`.
    file: Path | None = None

    def resolved(self, base: Path) -> Self:
        """Return the section with a relative ``file`` placed under ``base``."""
        if self.file is None:
            return self
        return self.model_copy(update={"file": _under(base, self.file)})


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
    """The ``evalsets`` section: where the eval sets are."""

    #: The committed set of fictional postings.
    synthetic_dir: Path = Path("evalsets/synthetic")
    #: The local set of real postings (gitignored); ``None`` to leave it out.
    real_dir: Path | None = Path("data/evalsets/real")

    def resolved(self, base: Path) -> Self:
        """Return the section with relative directories placed under ``base``."""
        return self.model_copy(update={
            "synthetic_dir": _under(base, self.synthetic_dir),
            "real_dir": None if self.real_dir is None else _under(base, self.real_dir),
        })


class AppConfig(FrozenModel):
    """The whole configuration file."""

    logging: LoggingConfig = Field(default_factory=LoggingConfig)
    database: DatabaseConfig = Field(default_factory=DatabaseConfig)
    evalsets: EvalsetsConfig = Field(default_factory=EvalsetsConfig)

    def resolved(self, base: Path) -> Self:
        """Return the config with every relative path placed under ``base``.

        Args:
            base: The directory of the config file.
        """
        return self.model_copy(update={
            "logging": self.logging.resolved(base),
            "evalsets": self.evalsets.resolved(base),
        })

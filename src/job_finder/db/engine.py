"""job_finder/db/engine.py — Build the database URL and engine, and open sessions.

The connection settings come from the ``database`` config section. The
password comes only from the :data:`PASSWORD_ENV_VAR` environment variable,
so it never sits in a config file. Log URLs with :func:`safe_url`, which hides
the password. A command opens its session with :func:`session_scope`.
"""

import logging
import os
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import URL, Engine, create_engine
from sqlalchemy.orm import Session

from job_finder.config.models import DatabaseConfig

MODULE_LOGGER_NAME = "job_finder.db.engine"
logger = logging.getLogger(MODULE_LOGGER_NAME)

#: Environment variable holding the database password.
PASSWORD_ENV_VAR = "JOB_FINDER_DB_PASSWORD"
#: SQLAlchemy dialect and driver.
DRIVERNAME = "postgresql+psycopg"


class MissingPasswordError(RuntimeError):
    """The database password is not set in the environment."""


def database_url(config: DatabaseConfig, password: str | None = None) -> URL:
    """Return the URL of the configured database.

    Args:
        config: The ``database`` config section.
        password: The password. ``None`` reads :data:`PASSWORD_ENV_VAR`.

    Returns:
        A ``postgresql+psycopg`` URL.

    Raises:
        MissingPasswordError: If no password is given and the environment
            variable is unset or empty.
    """
    if password is None:
        password = os.environ.get(PASSWORD_ENV_VAR)
    if not password:
        logger.error("database password not set")
        raise MissingPasswordError(
            f"{PASSWORD_ENV_VAR} is not set; set it to the POSTGRES_PASSWORD "
            "value in secrets/.env"
        )
    return URL.create(
        DRIVERNAME,
        username=config.user,
        password=password,
        host=config.host,
        port=config.port,
        database=config.name,
    )


def safe_url(url: URL) -> str:
    """Render a URL for logs and messages, with the password hidden."""
    return url.render_as_string(hide_password=True)


def create_db_engine(url: URL) -> Engine:
    """Create an engine that checks pooled connections before use.

    Args:
        url: The database URL.

    Returns:
        A new engine. The caller disposes of it.
    """
    logger.debug("Creating engine for %s", safe_url(url))
    return create_engine(url, pool_pre_ping=True)


@contextmanager
def session_scope(config: DatabaseConfig) -> Iterator[Session]:
    """Open a session on the configured database for one command.

    The caller commits; what it doesn't commit is rolled back when the block
    ends. The engine is disposed afterwards.

    Args:
        config: The ``database`` config section.

    Raises:
        MissingPasswordError: If the password is not set.
    """
    engine = create_db_engine(database_url(config))
    try:
        with Session(engine) as session:
            yield session
    finally:
        engine.dispose()

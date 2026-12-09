"""job_finder/db/migrations/env.py — Alembic environment, run by every db command.

The database URL arrives in ``config.attributes["url"]`` from
:func:`job_finder.db.main.alembic_config`; there is no ``alembic.ini``. Only
online migrations are supported.
"""

from alembic import context
from sqlalchemy import URL, create_engine, pool

import job_finder.db.models  # noqa: F401  (registers the tables on Base.metadata)
from job_finder.db.base import Base

config = context.config
target_metadata = Base.metadata


def run_migrations_online() -> None:
    """Run the migrations on a live connection to the configured database."""
    url: URL = config.attributes["url"]
    engine = create_engine(url, poolclass=pool.NullPool)
    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                compare_type=True,
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():  # pragma: no cover
    raise RuntimeError(
        "offline (--sql) migrations are not supported; "
        "run `python -m job_finder db migrate`"
    )
run_migrations_online()

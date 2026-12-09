"""job_finder/db — Postgres access: engine, declarative models and migrations.

SQLAlchemy 2 models (:mod:`job_finder.db.models`) are the source of truth for
the schema. Alembic revisions under ``db/migrations/versions`` are generated
from them and reviewed by hand. :mod:`job_finder.db.main` runs Alembic for the
``python -m job_finder db`` commands.
"""

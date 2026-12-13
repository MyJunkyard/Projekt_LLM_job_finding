"""job_finder/db — Postgres access: engine, declarative models and migrations.

SQLAlchemy 2 table models are the source of truth for the schema. Each
feature keeps its own (``profile/tables.py``) and :mod:`job_finder.schema`
gathers them, so this package imports no feature. Alembic revisions under
``db/migrations/versions`` are generated from them and reviewed by hand.
:mod:`job_finder.db.migrate` runs Alembic for the ``python -m job_finder db``
commands.
"""

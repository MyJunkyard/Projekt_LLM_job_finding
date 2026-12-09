"""job_finder/db/base.py — The declarative base every table model inherits.

The metadata carries a constraint naming convention, so Alembic autogenerate
produces stable, predictable constraint names that later migrations can
reference.
"""

from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

#: Constraint name templates used by :data:`Base.metadata`.
NAMING_CONVENTION: dict[str, str] = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Declarative base for all table models."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)

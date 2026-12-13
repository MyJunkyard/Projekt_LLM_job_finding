"""job_finder/db/base.py — The declarative base every table model inherits.

The metadata carries a constraint naming convention, so Alembic autogenerate
produces stable, predictable constraint names that later migrations can
reference.

A column annotated with a ``StrEnum`` (``kind: Mapped[SkillKind]``) is stored
as a plain ``VARCHAR`` holding the member's value, reads back as the member,
and gets a CHECK named after the column (``ck_skill_kind``) that lists the
enum's values. So a value set is defined once, by its enum, and the database
refuses what the model refuses.
"""

from enum import StrEnum
from typing import Any

from sqlalchemy import CheckConstraint, Enum, MetaData, Table
from sqlalchemy.orm import DeclarativeBase

#: Constraint name templates used by :data:`Base.metadata`.
NAMING_CONVENTION: dict[str, str] = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


def enum_values(enum: type[StrEnum]) -> list[str]:
    """The stored values of an enum's members, in definition order."""
    return [member.value for member in enum]


def one_of(column: str, values: list[str]) -> str:
    """SQL that holds when ``column`` is one of ``values``."""
    return f"{column} IN ({', '.join(f"'{value}'" for value in values)})"


#: How a ``StrEnum`` column is stored. The type makes no CHECK of its own: it
#: would be named after the enum, so two columns of one enum in a table
#: (``start_precision``, ``end_precision``) would clash. :class:`Base` adds
#: one per column instead.
_ENUM_TYPE = Enum(
    StrEnum,
    native_enum=False,
    create_constraint=False,
    length=None,
    values_callable=enum_values,
)


def _add_enum_checks(table: Table) -> None:
    for column in table.columns:
        if isinstance(column.type, Enum):
            table.append_constraint(
                CheckConstraint(one_of(column.name, column.type.enums),
                                name=column.name)
            )


class Base(DeclarativeBase):
    """Declarative base for all table models."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map = {StrEnum: _ENUM_TYPE}

    def __init_subclass__(cls, **kwargs: Any) -> None:
        """Map the class, then give each of its enum columns a CHECK."""
        super().__init_subclass__(**kwargs)
        table = cls.__dict__.get("__table__")
        if isinstance(table, Table):
            _add_enum_checks(table)

"""Unit tests for stage-boundary contracts — the models and their tables agree.

The profile crosses one boundary: the pydantic model and Postgres. Value sets
are enums of the model; these tests pin that every enum column refuses what
the enum refuses, and that ID and code formats use the model's patterns, so
a value the model accepts is never refused by the database, and the reverse.
"""

from sqlalchemy import CheckConstraint, Enum, Table
from sqlalchemy.orm import configure_mappers

from job_finder.common.types import SHA256_PATTERN
from job_finder.profile import tables
from job_finder.profile.ids import ITEM_ID_PATTERN, ROLE_ID_PATTERN, SKILL_ID_PATTERN
from job_finder.profile.model.basics import COUNTRY_CODE_PATTERN, LANGUAGE_CODE_PATTERN
from job_finder.schema import TABLE_MODULES, metadata


def _checks(table: Table) -> list[str]:
    return [str(c.sqltext) for c in table.constraints if isinstance(c, CheckConstraint)]


class TestSchema:
    """Pins that schema.py registers every feature's tables."""

    def test_profile_tables_registered(self) -> None:
        """Positive: the profile's tables are on the one metadata."""
        assert tables in TABLE_MODULES
        assert {"basics", "role", "item", "skill", "skill_relation"} <= set(
            metadata.tables
        )

    def test_relationships_configure(self) -> None:
        """Positive: every mapper and relationship resolves without a database."""
        configure_mappers()
        assert tables.Role.items.property.viewonly


class TestValueSets:
    """Pins that every enum column is checked against exactly its enum."""

    def test_every_enum_column_has_its_check(self) -> None:
        """Positive: each enum column lists its enum's values, in order."""
        enum_columns = [
            (table, column)
            for table in metadata.tables.values()
            for column in table.columns
            if isinstance(column.type, Enum)
        ]
        assert len(enum_columns) >= 15
        for table, column in enum_columns:
            assert isinstance(column.type, Enum)
            enum_class = column.type.enum_class
            assert enum_class is not None
            values = ", ".join(f"'{member.value}'" for member in enum_class)
            assert f"{column.name} IN ({values})" in _checks(table)

    def test_formats_use_the_model_patterns(self) -> None:
        """Positive: ID, code and hash checks use the model's patterns."""
        for table, column, pattern in (
            ("role", "id", ROLE_ID_PATTERN),
            ("item", "id", ITEM_ID_PATTERN),
            ("skill", "id", SKILL_ID_PATTERN),
            ("basics", "country_code", COUNTRY_CODE_PATTERN),
            ("spoken_language", "code", LANGUAGE_CODE_PATTERN),
            ("item_text", "source_hash", SHA256_PATTERN),
        ):
            assert f"{column} ~ '{pattern}'" in _checks(metadata.tables[table])

    def test_text_tables_share_the_text_rules(self) -> None:
        """Negative: every text table refuses an EN translation or a bare one."""
        for name in ("basics_text", "role_text", "item_text"):
            checks = _checks(metadata.tables[name])
            assert "(lang = 'en') = (status = 'source')" in checks
            assert "(status = 'source') = (source_hash IS NULL)" in checks

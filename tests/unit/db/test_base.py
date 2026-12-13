"""Unit tests for db/base.py — StrEnum columns and their CHECKs."""

from enum import StrEnum

from sqlalchemy import CheckConstraint, Enum, MetaData
from sqlalchemy.orm import Mapped, mapped_column

from job_finder.db.base import NAMING_CONVENTION, Base, enum_values, one_of


class _Size(StrEnum):
    SMALL = "small"
    LARGE = "large"


class _ScratchBase(Base):
    """Keeps the test table off the application's metadata."""

    __abstract__ = True
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class _Box(_ScratchBase):
    __tablename__ = "box"

    id: Mapped[int] = mapped_column(primary_key=True)
    size: Mapped[_Size]
    lid_size: Mapped[_Size | None]


def _checks() -> dict[str, str]:
    return {
        str(c.name): str(c.sqltext)
        for c in _Box.__table__.constraints
        if isinstance(c, CheckConstraint)
    }


class TestEnumColumns:
    """Pins how a StrEnum annotation becomes a column and a CHECK."""

    def test_stored_as_plain_values(self) -> None:
        """Positive: an unbounded non-native enum over the members' values."""
        column_type = _Box.__table__.c.size.type
        assert isinstance(column_type, Enum)
        assert not column_type.native_enum
        assert column_type.length is None
        assert column_type.enums == ["small", "large"]
        assert column_type.enum_class is _Size

    def test_one_check_per_column(self) -> None:
        """Negative: two columns of one enum don't share a CHECK name."""
        assert _checks() == {
            "ck_box_size": "size IN ('small', 'large')",
            "ck_box_lid_size": "lid_size IN ('small', 'large')",
        }

    def test_not_on_the_application_metadata(self) -> None:
        """Positive: the scratch table stays off Base.metadata."""
        assert "box" not in Base.metadata.tables


class TestHelpers:
    """Pins the SQL helpers."""

    def test_enum_values_in_order(self) -> None:
        """Positive: values, not names, in definition order."""
        assert enum_values(_Size) == ["small", "large"]

    def test_one_of(self) -> None:
        """Positive: a quoted IN list."""
        assert one_of("kind", ["a", "b"]) == "kind IN ('a', 'b')"

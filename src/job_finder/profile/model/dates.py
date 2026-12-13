"""job_finder/profile/model/dates.py — Dates with year or month precision, and periods.

CV dates are a year (``2018``) or a month (``2018-03``), never a day.
:class:`PartialDate` is such a date; :class:`Period` is a start and an
optional end (unset: still ongoing). A year-precise end covers its whole year,
so ``2020-05`` to ``2020`` is a valid period.
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated, Self

from pydantic import PlainSerializer, PlainValidator, model_validator

from job_finder.common.models import FrozenModel

_DATE_PATTERN = re.compile(r"(\d{4})(?:-(\d{2}))?")


class Precision(StrEnum):
    """How precise a :class:`PartialDate` is."""

    YEAR = "year"
    MONTH = "month"


@dataclass(frozen=True)
class PartialDate:
    """A date with year or month precision: ``2018`` or ``2018-03``."""

    year: int
    month: int | None = None

    def __post_init__(self) -> None:
        """Check that the year has four digits and the month is 1–12."""
        if not 1000 <= self.year <= 9999:
            raise ValueError(f"year {self.year} is out of range")
        if self.month is not None and not 1 <= self.month <= 12:
            raise ValueError(f"month {self.month} is out of range")

    @classmethod
    def parse(cls, value: object) -> PartialDate:
        """Read ``2018``, ``'2018'``, ``'2018-03'`` or a :class:`PartialDate`.

        Raises:
            ValueError: For anything else, including a full date.
        """
        if isinstance(value, PartialDate):
            return value
        if isinstance(value, int) and not isinstance(value, bool):
            return cls(value)
        if isinstance(value, str) and (match := _DATE_PATTERN.fullmatch(value)):
            month = match.group(2)
            return cls(int(match.group(1)), int(month) if month else None)
        raise ValueError(
            f"expected a year (2018) or a year and month ('2018-03'), got {value!r}"
        )

    @property
    def precision(self) -> Precision:
        """``month`` if the month is known, else ``year``."""
        return Precision.YEAR if self.month is None else Precision.MONTH

    def first_month(self) -> tuple[int, int]:
        """The first month the date covers, as ``(year, month)``."""
        return (self.year, self.month or 1)

    def last_month(self) -> tuple[int, int]:
        """The last month the date covers, as ``(year, month)``."""
        return (self.year, self.month or 12)

    def dump(self) -> int | str:
        """The plain form: ``2018`` or ``'2018-03'``."""
        return self.year if self.month is None else f"{self.year}-{self.month:02d}"


#: A :class:`PartialDate` field: validated with :meth:`PartialDate.parse`,
#: dumped with :meth:`PartialDate.dump`.
YearMonth = Annotated[
    PartialDate,
    PlainValidator(PartialDate.parse),
    PlainSerializer(PartialDate.dump, return_type=int | str),
]


class Period(FrozenModel):
    """A start and an optional end; no end means it is still ongoing."""

    start: YearMonth
    end: YearMonth | None = None

    @model_validator(mode="after")
    def _end_not_before_start(self) -> Self:
        if self.end is not None and self.end.last_month() < self.start.first_month():
            raise ValueError(
                f"end {self.end.dump()} is before start {self.start.dump()}"
            )
        return self

    @property
    def ongoing(self) -> bool:
        """True if the period has no end."""
        return self.end is None

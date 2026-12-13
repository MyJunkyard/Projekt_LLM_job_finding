"""Unit tests for profile/model/dates.py — partial dates and periods."""

from datetime import date

import pytest
from pydantic import ValidationError

from job_finder.profile.model import PartialDate, Period, Precision


class TestPartialDate:
    """Pins the accepted forms and the plain form."""

    @pytest.mark.parametrize(
        ("value", "expected"),
        [(2018, PartialDate(2018)), ("2018", PartialDate(2018)),
         ("2018-03", PartialDate(2018, 3)), (PartialDate(2018), PartialDate(2018))],
    )
    def test_parses_year_and_month(self, value: object, expected: PartialDate) -> None:
        """Positive: a year or a year and month, as int or string."""
        assert PartialDate.parse(value) == expected

    @pytest.mark.parametrize(
        "value", ["2018-03-01", date(2018, 3, 1), True, "18", "2018-13", 99999]
    )
    def test_rejects_other_forms(self, value: object) -> None:
        """Negative: full dates, bools and out-of-range values are refused."""
        with pytest.raises(ValueError, match="year|month"):
            PartialDate.parse(value)

    def test_precision_and_months(self) -> None:
        """Positive: a year covers January to December; a month only itself."""
        year, month = PartialDate(2018), PartialDate(2018, 3)
        assert (year.precision, month.precision) == (Precision.YEAR, Precision.MONTH)
        assert (year.first_month(), year.last_month()) == ((2018, 1), (2018, 12))
        assert (month.first_month(), month.last_month()) == ((2018, 3), (2018, 3))

    def test_dump_is_the_short_form(self) -> None:
        """Positive: a year dumps as int, a month as 'YYYY-MM'."""
        assert (PartialDate(2018).dump(), PartialDate(2018, 3).dump()) == (
            2018, "2018-03"
        )


class TestPeriod:
    """Pins the order check and the plain form."""

    def test_ongoing_without_end(self) -> None:
        """Positive: no end means ongoing."""
        assert Period(start=PartialDate(2023, 3)).ongoing

    def test_year_end_covers_its_whole_year(self) -> None:
        """Positive: a 2020 end is not before a 2020-05 start."""
        period = Period.model_validate({"start": "2020-05", "end": 2020})
        assert not period.ongoing
        assert period.model_dump(mode="json") == {"start": "2020-05", "end": 2020}

    def test_end_before_start_rejected(self) -> None:
        """Negative: an end before the start fails validation."""
        with pytest.raises(ValidationError, match="end 2020-01 is before start"):
            Period.model_validate({"start": "2020-05", "end": "2020-01"})

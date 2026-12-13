"""Unit tests for profile/model/basics.py — the header and spoken languages."""

from typing import Any

import pytest
from pydantic import ValidationError

from job_finder.profile.model import Basics, CefrLevel, SpokenLanguage


class TestBasics:
    """Pins the header's rules."""

    def test_minimal_header(self) -> None:
        """Positive: a name is enough; texts default to none."""
        basics = Basics(full_name="Ewa")
        assert len(basics.texts) == 0

    @pytest.mark.parametrize(
        ("fields", "message"),
        [
            ({"links": [{"network": "Git", "url": "a"},
                        {"network": "Git", "url": "b"}]},
             "duplicate link network 'Git'"),
            ({"country_code": "pl"}, "country_code"),
            ({"full_name": ""}, "full_name"),
        ],
    )
    def test_invalid(self, fields: dict[str, Any], message: str) -> None:
        """Negative: repeated networks, lowercase country codes, empty names fail."""
        with pytest.raises(ValidationError, match=message):
            Basics.model_validate({"full_name": "Ewa"} | fields)


class TestSpokenLanguage:
    """Pins the level and code formats."""

    def test_any_iso_language(self) -> None:
        """Positive: any ISO 639-1 code, with a CEFR level or native."""
        language = SpokenLanguage.model_validate({"code": "es", "level": "native"})
        assert language.level is CefrLevel.NATIVE

    @pytest.mark.parametrize("fields", [{"level": "B3"}, {"code": "deu"},
                                        {"certificate": "r01"}])
    def test_invalid(self, fields: dict[str, Any]) -> None:
        """Negative: unknown levels, long codes and non-item certificates fail."""
        with pytest.raises(ValidationError):
            SpokenLanguage.model_validate({"code": "de", "level": "B2"} | fields)

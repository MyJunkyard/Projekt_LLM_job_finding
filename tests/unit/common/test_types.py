"""Unit tests for common/types.py and common/models.py — shared value types."""

import pytest
from pydantic import TypeAdapter, ValidationError

from job_finder.common.models import FrozenModel
from job_finder.common.types import Lang, Sha256, Slug


class _Tagged(FrozenModel):
    lang: Lang
    tag: Slug


class TestLang:
    """Pins the languages in scope and their order."""

    def test_members_in_display_order(self) -> None:
        """Positive: English first, then Polish and German."""
        assert list(Lang) == ["en", "pl", "de"]

    def test_validates_from_and_dumps_to_code(self) -> None:
        """Positive: the YAML/JSON form is the plain code."""
        model = _Tagged.model_validate({"lang": "pl", "tag": "x"})
        assert model.lang is Lang.PL
        assert model.model_dump(mode="json") == {"lang": "pl", "tag": "x"}

    def test_unknown_language_rejected(self) -> None:
        """Negative: a language out of scope fails validation."""
        with pytest.raises(ValidationError):
            _Tagged.model_validate({"lang": "fr", "tag": "x"})


class TestStringFormats:
    """Pins the slug and hash formats."""

    @pytest.mark.parametrize("value", ["fastapi", "mode-remote-eu", "c99"])
    def test_valid_slugs(self, value: str) -> None:
        """Positive: lowercase words joined by single hyphens."""
        assert TypeAdapter(Slug).validate_python(value) == value

    @pytest.mark.parametrize("value", ["FastAPI", "a--b", "-a", "a_b", ""])
    def test_invalid_slugs(self, value: str) -> None:
        """Negative: capitals, doubled or edge hyphens, underscores, empty."""
        with pytest.raises(ValidationError):
            TypeAdapter(Slug).validate_python(value)

    def test_sha256_format(self) -> None:
        """Negative: only 64 lowercase hex characters pass."""
        TypeAdapter(Sha256).validate_python("0" * 64)
        for bad in ("0" * 63, "A" * 64):
            with pytest.raises(ValidationError):
                TypeAdapter(Sha256).validate_python(bad)


class TestFrozenModel:
    """Pins that every model rejects unknown keys and can't be changed."""

    def test_unknown_key_rejected(self) -> None:
        """Negative: an extra key fails validation."""
        with pytest.raises(ValidationError):
            _Tagged.model_validate({"lang": "en", "tag": "x", "extra": 1})

    def test_immutable(self) -> None:
        """Negative: assigning a field raises."""
        model = _Tagged(lang=Lang.EN, tag="x")
        with pytest.raises(ValidationError):
            model.tag = "y"  # type: ignore[misc]

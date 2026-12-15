"""Unit tests for profile/model/texts.py — source and translation rules, staleness."""

from typing import Any

import pytest
from pydantic import ValidationError

from job_finder.common.hashing import json_hash
from job_finder.common.types import Lang
from job_finder.profile.model import ItemText, Texts, TextStatus

_EN = {"text": "Built an API."}


def _texts(data: dict[str, Any]) -> Texts[ItemText]:
    return Texts[ItemText].model_validate(data)


class TestRules:
    """Pins the EN-source rule and the status of translations."""

    def test_ordered_en_pl_de(self) -> None:
        """Positive: whatever the input order, texts come out en, pl, de."""
        texts = _texts({
            "de": {"text": "x", "status": "draft"},
            "en": _EN,
            "pl": {"text": "x", "status": "reviewed"},
        })
        assert list(texts) == [Lang.EN, Lang.PL, Lang.DE]
        assert texts[Lang.EN].status is TextStatus.SOURCE

    def test_empty_is_allowed(self) -> None:
        """Positive: no texts at all is valid here; owners decide if they need one."""
        assert len(_texts({})) == 0
        assert _texts({}).source is None

    @pytest.mark.parametrize(
        ("data", "message"),
        [
            ({"pl": {"text": "x", "status": "draft"}}, "need an 'en' text"),
            ({"en": {"text": "x", "status": "reviewed"}}, "the en text is the source"),
            ({"en": {"text": "x", "source_hash": "0" * 64}}, "is the source"),
            ({"en": _EN, "pl": {"text": "x"}}, "pl text needs a status"),
            ({"en": _EN, "fr": {"text": "x", "status": "draft"}}, "fr"),
        ],
    )
    def test_invalid(self, data: dict[str, Any], message: str) -> None:
        """Negative: EN is required and unmarked; translations need a status."""
        with pytest.raises(ValidationError, match=message):
            _texts(data)


class TestHashes:
    """Pins the content hash, staleness and filling in hashes."""

    def test_content_hash_ignores_review_fields(self) -> None:
        """Positive: status and source_hash don't change the hash; content does."""
        base = ItemText(text="Built an API.")
        reviewed = ItemText(text="Built an API.", status=TextStatus.REVIEWED,
                            source_hash="0" * 64)
        assert base.content_hash() == reviewed.content_hash()
        assert base.content_hash() != ItemText(text="Built an API!").content_hash()

    def test_content_hash_leaves_out_unset_fields(self) -> None:
        """Positive: stored hashes stay valid when a text model gains a field."""

        class WiderItemText(ItemText):
            note: str | None = None

        text = ItemText(text="Built an API.")
        assert text.content_hash() == json_hash({"text": "Built an API."})
        assert WiderItemText(text="Built an API.").content_hash() == (
            text.content_hash()
        )

    def test_with_source_hashes_fills_only_missing(self) -> None:
        """Positive: unhashed translations get the EN hash; hashed ones keep theirs."""
        texts = _texts({
            "en": _EN,
            "pl": {"text": "x", "status": "reviewed"},
            "de": {"text": "x", "status": "draft", "source_hash": "0" * 64},
        }).with_source_hashes()
        current = ItemText(text="Built an API.").content_hash()
        assert texts[Lang.PL].source_hash == current
        assert texts[Lang.DE].source_hash == "0" * 64
        assert texts[Lang.EN].source_hash is None

    def test_stale_lists_translations_of_another_source(self) -> None:
        """Negative: a hash of another EN text is stale; a missing hash is not."""
        texts = _texts({
            "en": _EN,
            "pl": {"text": "x", "status": "reviewed"},
            "de": {"text": "x", "status": "draft", "source_hash": "0" * 64},
        })
        assert texts.stale() == (Lang.DE,)
        assert texts.with_source_hashes().stale() == (Lang.DE,)
        assert _texts({}).stale() == ()
        assert _texts({}).with_source_hashes() == _texts({})

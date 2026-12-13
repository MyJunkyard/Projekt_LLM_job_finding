"""Unit tests for profile/model/master.py — cross-entity rules and lookups."""

import copy
from collections.abc import Callable
from typing import Any

import pytest
from pydantic import ValidationError

from job_finder.common.types import Lang
from job_finder.profile.model import MasterProfile, StaleText


def _role(data: dict[str, Any], role_id: str) -> dict[str, Any]:
    return next(role for role in data["roles"] if role["id"] == role_id)


class TestRules:
    """Pins the rules that span the whole profile, on the synthetic persona."""

    def test_persona_is_valid(self, persona: MasterProfile) -> None:
        """Positive: the committed persona passes every rule."""
        assert len(list(persona.all_items())) == 15
        assert len(persona.skills) == 25

    @pytest.mark.parametrize(
        ("change", "message"),
        [
            (lambda d: _role(d, "r02")["items"][0].update(id="i001"),
             "duplicate item id 'i001'"),
            (lambda d: d["roles"].append(copy.deepcopy(d["roles"][0])),
             "duplicate role id 'r01'"),
            (lambda d: _role(d, "r03")["items"][0]["skills"].update(kafka="core"),
             "skill 'kafka' is not in `skills`"),
            (lambda d: _role(d, "r03")["items"][0]["skills"].update(
                {"relational-databases": "core"}), "is a concept"),
            (lambda d: d["items"][0].pop("period"),
             "standalone item i013: needs a start date"),
            (lambda d: d["languages"][2].update(certificate="i099"),
             "certificate i099 is not an item"),
            (lambda d: d["languages"].append({"code": "pl", "level": "C1"}),
             "duplicate language 'pl'"),
        ],
    )
    def test_broken_profile_is_refused(
        self,
        persona: MasterProfile,
        change: Callable[[dict[str, Any]], None],
        message: str,
    ) -> None:
        """Negative: each broken rule fails validation with a readable message."""
        data = persona.model_dump(mode="json")
        change(data)
        with pytest.raises(ValidationError, match=message):
            MasterProfile.model_validate(data)


class TestLookups:
    """Pins finding items and skills, and walking all items."""

    def test_item_and_skill(self, persona: MasterProfile) -> None:
        """Positive: items in roles and standalone ones are found by ID."""
        assert persona.item("i007").kind == "achievement"
        assert persona.item("i013").kind == "certificate"
        assert persona.skill("fastapi").name == "FastAPI"

    def test_unknown_ids_raise(self, persona: MasterProfile) -> None:
        """Negative: an unknown ID raises KeyError."""
        with pytest.raises(KeyError):
            persona.item("i999")
        with pytest.raises(KeyError):
            persona.skill("cobol")

    def test_all_items_pairs_items_with_roles(
        self, persona: MasterProfile
    ) -> None:
        """Positive: role items first, with their role; standalone items with None."""
        pairs = [(role.id if role else None, item.id)
                 for role, item in persona.all_items()]
        assert pairs[0] == ("r01", "i001")
        assert pairs[-3:] == [(None, "i013"), (None, "i014"), (None, "i015")]


class TestTranslations:
    """Pins staleness across the profile and filling in source hashes."""

    def test_persona_has_one_stale_text(self, persona: MasterProfile) -> None:
        """Positive: only the deliberately outdated German text of i007."""
        assert persona.stale_texts() == (StaleText("item i007", Lang.DE),)
        assert str(persona.stale_texts()[0]) == "item i007: de"

    def test_with_source_hashes_hashes_every_translation(
        self, persona: MasterProfile
    ) -> None:
        """Positive: afterwards every translation has a hash; staleness is kept."""
        hashed = persona.with_source_hashes()
        for _, texts in hashed.texts_by_owner():
            for lang, text in texts.items():
                assert (text.source_hash is None) == (lang == Lang.EN)
        assert hashed.stale_texts() == persona.stale_texts()
        assert hashed.item("i003").texts[Lang.PL].source_hash is not None

"""Unit tests for profile/model/experience.py — roles, items and their kinds."""

from typing import Any

import pytest
from pydantic import ValidationError

from job_finder.profile.model import Item, ItemKind, Role, Weight


def _item(**fields: Any) -> dict[str, Any]:
    return {"id": "i001", "kind": "achievement",
            "texts": {"en": {"text": "Did a thing."}}} | fields


def _role(**fields: Any) -> dict[str, Any]:
    return {"id": "r01", "kind": "work", "organisation": "Firma",
            "period": {"start": "2020-01"},
            "texts": {"en": {"title": "Engineer"}}} | fields


class TestItemKind:
    """Pins which kinds are bullets."""

    def test_bullets(self) -> None:
        """Positive: achievements and responsibilities are the bullets."""
        assert {kind for kind in ItemKind if kind.is_bullet} == {
            ItemKind.ACHIEVEMENT, ItemKind.RESPONSIBILITY
        }


class TestItem:
    """Pins the text rule per kind."""

    def test_valid_item(self) -> None:
        """Positive: a bullet with text and weighted skills."""
        item = Item.model_validate(_item(skills={"python": "core"}))
        assert item.skills == {"python": Weight.CORE}
        assert item.period is None

    def test_titled_kind_with_optional_text(self) -> None:
        """Positive: a certificate needs a title only."""
        item = Item.model_validate(_item(kind="certificate",
                                         texts={"en": {"title": "Goethe B2"}}))
        assert item.texts.source is not None and item.texts.source.text is None

    @pytest.mark.parametrize(
        ("fields", "message"),
        [
            ({"texts": {"en": {"title": "T"}}}, "the en text needs `text`"),
            ({"kind": "certificate", "texts": {"en": {"text": "T"}}},
             "needs a `title`"),
            ({"texts": {}}, "needs an 'en' text"),
            ({"period": {"start": "2020-05", "end": "2020-01"}}, "is before start"),
            ({"skills": {"python": "main"}}, "skills"),
            ({"id": "i1"}, "id"),
        ],
    )
    def test_invalid(self, fields: dict[str, Any], message: str) -> None:
        """Negative: missing text or title, bad periods, weights and IDs fail."""
        with pytest.raises(ValidationError, match=message):
            Item.model_validate(_item(**fields))


class TestRole:
    """Pins the role's required parts."""

    def test_valid_role_with_items(self) -> None:
        """Positive: a current role holding an item."""
        role = Role.model_validate(_role(items=[_item()]))
        assert role.period.ongoing
        assert [item.id for item in role.items] == ["i001"]

    @pytest.mark.parametrize(
        ("fields", "message"),
        [
            ({"texts": {}}, "needs an 'en' text"),
            ({"period": None}, "period"),
            ({"kind": "hobby"}, "kind"),
            ({"organisation": ""}, "organisation"),
        ],
    )
    def test_invalid(self, fields: dict[str, Any], message: str) -> None:
        """Negative: a role needs texts, a period, a known kind, an organisation."""
        with pytest.raises(ValidationError, match=message):
            Role.model_validate(_role(**fields))

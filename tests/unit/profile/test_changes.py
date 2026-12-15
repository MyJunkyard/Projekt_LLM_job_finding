"""Unit tests for profile/changes.py — the import plan, diff and retired IDs."""

from collections.abc import Callable
from typing import Any

import pytest

from job_finder.common.types import Lang
from job_finder.profile.changes import (
    Action,
    Change,
    Entity,
    ProfileImportError,
    diff,
    plan_import,
)
from job_finder.profile.ids import KnownIds
from job_finder.profile.model import MasterProfile, StaleText


def _edit(
    profile: MasterProfile, change: Callable[[dict[str, Any]], Any]
) -> MasterProfile:
    data = profile.model_dump(mode="json")
    change(data)
    return MasterProfile.model_validate(data)


def _role(data: dict[str, Any], role_id: str) -> dict[str, Any]:
    return next(role for role in data["roles"] if role["id"] == role_id)


def _skill(data: dict[str, Any], skill_id: str) -> dict[str, Any]:
    return next(skill for skill in data["skills"] if skill["id"] == skill_id)


def _edge_under_gitlab_ci(data: dict[str, Any]) -> None:
    """List the github-actions/gitlab-ci edge under its larger skill ID."""
    source = _skill(data, "github-actions")
    edge = next(e for e in source["relations"] if e["skill"] == "gitlab-ci")
    source["relations"].remove(edge)
    _skill(data, "gitlab-ci")["relations"].append(edge | {"skill": "github-actions"})


def _without_i011_and_mentoring(data: dict[str, Any]) -> None:
    role = _role(data, "r03")
    role["items"] = [item for item in role["items"] if item["id"] != "i011"]
    data["skills"] = [skill for skill in data["skills"] if skill["id"] != "mentoring"]


@pytest.fixture
def stored(persona: MasterProfile) -> MasterProfile:
    """The persona as it is after its first import: translations hashed."""
    return plan_import(None, persona, KnownIds()).profile


class TestPlan:
    """Pins the plan of a first import and of a re-import."""

    def test_first_import_adds_everything(
        self, persona: MasterProfile
    ) -> None:
        """Positive: every entry is an add; the stale translation is listed."""
        plan = plan_import(None, persona, KnownIds(), new_ids=("i016",))
        assert {change.action for change in plan.changes} == {Action.ADD}
        assert len(plan.changes) == 1 + 3 + 15 + 25 + 3
        assert plan.stale == (StaleText("item i007", Lang.DE),)
        assert plan.new_ids == ("i016",)

    def test_fills_translation_hashes(self, stored: MasterProfile) -> None:
        """Positive: the planned profile has a hash on every translation."""
        for _, texts in stored.texts_by_owner():
            assert all(text.source_hash for lang, text in texts.items()
                       if lang != Lang.EN)

    def test_reimport_changes_nothing(self, stored: MasterProfile) -> None:
        """Positive: importing what is stored plans no change."""
        assert plan_import(stored, stored, KnownIds()).changes == ()

    def test_symmetric_edge_under_either_skill_changes_nothing(
        self, stored: MasterProfile
    ) -> None:
        """Positive: listing an alternative edge under its other skill is no change."""
        assert plan_import(stored, _edit(stored, _edge_under_gitlab_ci),
                           KnownIds()).changes == ()

    def test_changed_english_text_makes_translations_stale(
        self, stored: MasterProfile
    ) -> None:
        """Negative: after an EN edit, the translations made from it are stale."""
        edited = _edit(stored, lambda d: _role(d, "r02")["items"][0]["texts"]["en"]
                       .update(text="Automated the weekly reports."))
        assert {str(s) for s in plan_import(stored, edited, KnownIds()).stale} == {
            "item i003: pl", "item i003: de", "item i007: de"
        }


class TestDiff:
    """Pins the change list."""

    def test_lists_changed_fields(self, stored: MasterProfile) -> None:
        """Positive: an edited item is a change of exactly the edited fields."""
        edited = _edit(stored, lambda d: _role(d, "r03")["items"][0]["skills"].update(
            docker="core"))
        assert diff(stored, edited) == (
            Change(Entity.ITEM, "i007", Action.CHANGE, ("skills",)),
        )

    def test_moved_item_is_a_change(self, stored: MasterProfile) -> None:
        """Positive: an item moved to another role changes role and position."""

        def move(data: dict[str, Any]) -> None:
            item = _role(data, "r02")["items"].pop(0)
            _role(data, "r03")["items"].append(item)

        changes = diff(stored, _edit(stored, move))
        assert Change(Entity.ITEM, "i003", Action.CHANGE, ("role", "position")) in (
            changes
        )

    def test_left_out_entries(self, stored: MasterProfile) -> None:
        """Positive: roles, items and skills are retired; languages removed."""

        def change(data: dict[str, Any]) -> None:
            _without_i011_and_mentoring(data)
            data["languages"] = data["languages"][:2]

        assert set(diff(stored, _edit(stored, change))) == {
            Change(Entity.ITEM, "i011", Action.RETIRE),
            Change(Entity.SKILL, "mentoring", Action.RETIRE),
            Change(Entity.LANGUAGE, "de", Action.REMOVE),
            # The entries after a removed one move up a position.
            Change(Entity.ITEM, "i012", Action.CHANGE, ("position",)),
        }

    def test_describe(self) -> None:
        """Positive: one readable line per change."""
        assert Change(Entity.ITEM, "i007", Action.CHANGE, ("skills", "texts")
                      ).describe() == "change item i007: skills, texts"
        assert Change(Entity.BASICS, "", Action.ADD).describe() == "add basics"
        assert Change(Entity.SKILL, "x", Action.RETIRE).describe() == "retire skill x"


class TestRetiredIds:
    """Pins that a retired ID can't come back."""

    @pytest.mark.parametrize(
        ("known", "message"),
        [
            (KnownIds(retired_items=frozenset({"i011"})),
             "item i011 is retired.*without an id"),
            (KnownIds(retired_skills=frozenset({"mentoring"})),
             "skill mentoring is retired.*with a new id"),
            (KnownIds(retired_roles=frozenset({"r01"})), "role r01 is retired"),
        ],
    )
    def test_refused(
        self, persona: MasterProfile, known: KnownIds, message: str
    ) -> None:
        """Negative: using a retired role, item or skill ID is refused."""
        with pytest.raises(ProfileImportError, match=message):
            plan_import(None, persona, known)

    def test_retired_ids_not_in_the_profile_are_fine(
        self, persona: MasterProfile
    ) -> None:
        """Positive: retired IDs the profile doesn't use don't block it."""
        known = KnownIds(retired_items=frozenset({"i099"}),
                         retired_skills=frozenset({"cobol"}))
        assert plan_import(None, persona, known).changes

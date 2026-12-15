"""Integration tests for profile/repository.py — the profile written and read back."""

from collections.abc import Callable
from datetime import date
from typing import Any

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from job_finder.profile import repository, tables
from job_finder.profile.changes import plan_import
from job_finder.profile.ids import KnownIds
from job_finder.profile.model import MasterProfile, Precision, SkillKind, TextStatus
from job_finder.profile.repository import EmptyProfileError
from job_finder.profile.yaml_file import dump_profile


def _edit(
    profile: MasterProfile, change: Callable[[dict[str, Any]], Any]
) -> MasterProfile:
    data = profile.model_dump(mode="json")
    change(data)
    return MasterProfile.model_validate(data)


def _role(data: dict[str, Any], role_id: str) -> dict[str, Any]:
    return next(role for role in data["roles"] if role["id"] == role_id)


def _check_now(session: Session) -> None:
    """Run the checks deferred to commit, as a commit would."""
    session.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))


@pytest.fixture
def stored(persona: MasterProfile) -> MasterProfile:
    """The persona as the first import writes it: translations hashed."""
    return plan_import(None, persona, KnownIds()).profile


class TestRead:
    """Pins reading an empty and a filled database."""

    def test_empty_database(self, db_session: Session) -> None:
        """Negative: reading before any import names the command to run."""
        with pytest.raises(EmptyProfileError, match="profile import"):
            repository.read_profile(db_session)
        state = repository.load_state(db_session)
        assert (state.profile, state.known) == (None, KnownIds())

    def test_round_trip_keeps_everything(
        self, seeded: Session, stored: MasterProfile
    ) -> None:
        """Positive: what is read equals what was written, down to the file text."""
        read = repository.read_profile(seeded)
        assert read == stored
        assert dump_profile(read) == dump_profile(stored)

    def test_writing_the_same_profile_again(
        self, seeded: Session, stored: MasterProfile
    ) -> None:
        """Positive: a second write of the same profile changes nothing."""
        repository.write_profile(seeded, stored)
        _check_now(seeded)
        state = repository.load_state(seeded)
        assert state.profile == stored
        assert plan_import(state.profile, stored, state.known).changes == ()


class TestStoredForm:
    """Pins how the model is stored: dates, statuses, edges, renamed columns."""

    def test_rows(self, seeded: Session) -> None:
        """Positive: dates are first days with a precision; enums are members."""
        role = seeded.get(tables.Role, "r03")
        assert role is not None
        assert (role.start_date, role.start_precision, role.end_date) == (
            date(2023, 3, 1), Precision.MONTH, None
        )
        statuses = dict(seeded.execute(
            select(tables.ItemText.lang, tables.ItemText.status)
            .where(tables.ItemText.item_id == "i004")
        ).all())
        assert statuses == {"en": TextStatus.SOURCE, "pl": TextStatus.REVIEWED,
                            "de": TextStatus.DRAFT}

    def test_symmetric_edge_stored_under_the_smaller_id(self, seeded: Session) -> None:
        """Positive: an alternative edge is one row, from the smaller skill ID."""
        edge = seeded.scalars(select(tables.SkillRelation).where(
            tables.SkillRelation.type == "alternative",
            tables.SkillRelation.to_skill == "gitlab-ci",
        )).one()
        assert edge.from_skill == "github-actions"

    def test_edge_listed_under_the_larger_id_round_trips(
        self, seeded: Session, stored: MasterProfile
    ) -> None:
        """Positive: an edge listed under gitlab-ci is one row and reads back equal."""

        def under_gitlab_ci(data: dict[str, Any]) -> None:
            skills = {skill["id"]: skill for skill in data["skills"]}
            source = skills["github-actions"]["relations"]
            edge = next(e for e in source if e["skill"] == "gitlab-ci")
            source.remove(edge)
            skills["gitlab-ci"]["relations"].append(edge | {"skill": "github-actions"})

        edited = _edit(stored, under_gitlab_ci)
        repository.write_profile(seeded, edited)
        assert repository.read_profile(seeded) == edited == stored
        assert seeded.scalar(select(func.count()).select_from(tables.SkillRelation)
                             .where(tables.SkillRelation.type == "alternative",
                                    tables.SkillRelation.to_skill == "gitlab-ci")) == 1


class TestRetirement:
    """Pins that entries left out are retired, kept and not read."""

    def test_left_out_entries_are_retired(
        self, seeded: Session, stored: MasterProfile
    ) -> None:
        """Positive: the rows stay with retired_at set; reading leaves them out."""

        def remove(data: dict[str, Any]) -> None:
            role = _role(data, "r03")
            role["items"] = [i for i in role["items"] if i["id"] != "i011"]
            data["skills"] = [s for s in data["skills"] if s["id"] != "mentoring"]

        repository.write_profile(seeded, _edit(stored, remove))
        item = seeded.get(tables.Item, "i011")
        assert item is not None and item.retired_at is not None
        assert item.role_id == "r03"
        read = repository.read_profile(seeded)
        assert "i011" not in {entry.id for _, entry in read.all_items()}
        assert "mentoring" not in read.skills
        known = repository.read_known_ids(seeded)
        assert ("i011" in known.items, known.retired_items) == (True, {"i011"})
        assert known.retired_skills == {"mentoring"}

    def test_writing_a_retired_id_raises(
        self, seeded: Session, stored: MasterProfile
    ) -> None:
        """Negative: a profile that brings a retired item back is refused."""

        def remove(data: dict[str, Any]) -> None:
            role = _role(data, "r03")
            role["items"] = [i for i in role["items"] if i["id"] != "i011"]

        repository.write_profile(seeded, _edit(stored, remove))
        with pytest.raises(ValueError, match="item i011 is retired"):
            repository.write_profile(seeded, stored)


class TestWriteOrder:
    """Pins the changes that need the three-step write."""

    def test_evidenced_skill_becomes_a_concept(
        self, seeded: Session, stored: MasterProfile
    ) -> None:
        """Positive: dropping a skill's evidence and making it a concept: one write."""

        def to_concept(data: dict[str, Any]) -> None:
            for role in data["roles"]:
                for item in role["items"]:
                    item["skills"].pop("python", None)
            for item in data["items"]:
                item["skills"].pop("python", None)
            next(s for s in data["skills"] if s["id"] == "python")["kind"] = "concept"
            data["skills"].append({
                "id": "python-3", "name": "Python 3", "kind": "language",
                "relations": [{"type": "broader", "skill": "python"}],
            })

        repository.write_profile(seeded, _edit(stored, to_concept))
        _check_now(seeded)
        assert repository.read_profile(seeded).skill("python").kind is SkillKind.CONCEPT

    def test_item_moves_to_another_role(
        self, seeded: Session, stored: MasterProfile
    ) -> None:
        """Positive: an item moved in the profile moves in the database."""

        def move(data: dict[str, Any]) -> None:
            source = _role(data, "r03")
            item = next(i for i in source["items"] if i["id"] == "i011")
            source["items"].remove(item)
            _role(data, "r02")["items"].insert(0, item)

        repository.write_profile(seeded, _edit(stored, move))
        read = repository.read_profile(seeded)
        assert [i.id for i in read.roles[1].items][0] == "i011"
        assert "i011" not in [i.id for i in read.roles[2].items]

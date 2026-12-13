"""Integration tests for the profile tables — constraints and triggers in Postgres.

The rules are tested on the tables directly, without the importer, so they
hold for any writer. Each test starts from the synthetic persona.
"""

from collections.abc import Callable
from datetime import date

import pytest
from sqlalchemy import delete, insert, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from job_finder.profile import tables

Write = Callable[[Session], object]


def _role(**fields: object) -> dict[str, object]:
    return {"id": "r09", "position": 9, "kind": "work", "organisation": "X",
            "start_date": date(2020, 1, 1), "start_precision": "year"} | fields


def _check_now(session: Session) -> None:
    """Run the checks deferred to commit, as a commit would."""
    session.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))


class TestNeverDeleted:
    """Pins that roles, items and skills are retired, not deleted."""

    @pytest.mark.parametrize(
        ("model", "entry_id"),
        [(tables.Role, "r01"), (tables.Item, "i015"), (tables.Skill, "kubernetes")],
    )
    def test_delete_is_refused(
        self, seeded: Session, model: type[tables.Role], entry_id: str
    ) -> None:
        """Negative: DELETE raises, naming the way to retire instead."""
        if entry_id == "kubernetes":
            seeded.execute(insert(tables.Skill).values(
                id="kubernetes", position=99, name="Kubernetes", kind="tool"))
        with pytest.raises(IntegrityError, match="set retired_at to retire it"):
            seeded.execute(delete(model).where(model.id == entry_id))

    def test_retire_then_reuse_is_refused(self, seeded: Session) -> None:
        """Negative: a retired role keeps its ID, so a new r01 can't be added."""
        seeded.execute(update(tables.Role).where(tables.Role.id == "r01")
                       .values(retired_at=text("now()")))
        with pytest.raises(IntegrityError, match="pk_role"):
            seeded.execute(insert(tables.Role).values(_role(id="r01")))


class TestConceptRule:
    """Pins that concepts have no evidence and at least one narrower skill."""

    def test_evidence_on_a_concept_is_refused(self, seeded: Session) -> None:
        """Negative: an item can't link to a concept skill."""
        with pytest.raises(IntegrityError, match="ci-cd is a concept"):
            seeded.execute(insert(tables.ItemSkill).values(
                item_id="i009", skill_id="ci-cd", weight="core", position=9))

    def test_evidenced_skill_cannot_become_a_concept(self, seeded: Session) -> None:
        """Negative: python has evidence, so it can't turn into a concept."""
        with pytest.raises(IntegrityError, match="python has evidence links"):
            seeded.execute(update(tables.Skill).where(tables.Skill.id == "python")
                           .values(kind="concept"))

    @pytest.mark.parametrize(
        "write",
        [
            lambda s: s.execute(insert(tables.Skill).values(
                id="message-queues", position=99, name="Message queues",
                kind="concept")),
            lambda s: s.execute(delete(tables.SkillRelation).where(
                tables.SkillRelation.to_skill == "relational-databases")),
        ],
        ids=["new-empty-concept", "last-member-removed"],
    )
    def test_concept_without_members_fails_at_commit(
        self, seeded: Session, write: Write
    ) -> None:
        """Negative: the check is deferred to commit, then fails."""
        write(seeded)
        with pytest.raises(IntegrityError, match="has no narrower skill"):
            _check_now(seeded)

    def test_members_can_be_replaced_within_a_transaction(
        self, seeded: Session
    ) -> None:
        """Positive: removing and re-adding the edge before commit is fine."""
        seeded.execute(delete(tables.SkillRelation).where(
            tables.SkillRelation.to_skill == "relational-databases"))
        seeded.execute(insert(tables.SkillRelation).values(
            from_skill="postgresql", to_skill="relational-databases", type="broader",
            source="user", position=0))
        _check_now(seeded)


class TestRowChecks:
    """Pins the CHECK constraints on single rows."""

    @pytest.mark.parametrize(
        ("write", "constraint"),
        [
            (lambda s: s.execute(insert(tables.Role).values(
                _role(start_date=date(2020, 3, 15), start_precision="month"))),
             "ck_role_start_first_day"),
            (lambda s: s.execute(insert(tables.Role).values(
                _role(start_date=date(2020, 3, 1)))),
             "ck_role_start_first_day"),
            (lambda s: s.execute(insert(tables.Role).values(
                _role(end_date=date(2019, 1, 1), end_precision="year"))),
             "ck_role_end_after_start"),
            (lambda s: s.execute(insert(tables.Role).values(_role(id="role-9"))),
             "ck_role_id_format"),
            (lambda s: s.execute(insert(tables.Role).values(_role(kind="hobby"))),
             "ck_role_kind"),
            (lambda s: s.execute(insert(tables.ItemText).values(
                item_id="i015", lang="pl", title="x", status="reviewed")),
             "ck_item_text_variant_has_hash"),
            (lambda s: s.execute(update(tables.ItemText).where(
                tables.ItemText.item_id == "i015").values(status="draft")),
             "ck_item_text_source_is_en"),
            (lambda s: s.execute(insert(tables.SkillRelation).values(
                from_skill="fastapi", to_skill="django", type="alternative",
                source="user", position=0)),
             "ck_skill_relation_symmetric_order"),
            (lambda s: s.execute(insert(tables.SkillRelation).values(
                from_skill="docker", to_skill="docker", type="broader",
                source="user", position=0)),
             "ck_skill_relation_no_self_edge"),
            (lambda s: s.execute(insert(tables.ItemSkill).values(
                item_id="i099", skill_id="python", weight="core", position=0)),
             "fk_item_skill_item_id_item"),
            (lambda s: s.execute(update(tables.Basics).values(id=2)),
             "ck_basics_single_row"),
            (lambda s: s.execute(update(tables.SpokenLanguage).where(
                tables.SpokenLanguage.code == "de").values(level="B3")),
             "ck_spoken_language_level"),
            (lambda s: s.execute(insert(tables.SkillLabel).values(
                skill_id="docker", lang="en", label="containers",
                source="cooccurrence", position=9)),
             "ck_skill_label_not_computed"),
            (lambda s: s.execute(insert(tables.SkillRelation).values(
                from_skill="django", to_skill="fastapi", type="alternative",
                source="cooccurrence", weight=-0.5, position=9)),
             "ck_skill_relation_weight_not_negative"),
        ],
        ids=["day-in-month", "month-in-year-date", "end-before-start", "id-format",
             "role-kind", "translation-without-hash", "en-not-source",
             "symmetric-order", "self-edge", "orphan-evidence", "second-basics",
             "level", "computed-label", "negative-weight"],
    )
    def test_invalid_rows_are_refused(
        self, seeded: Session, write: Write, constraint: str
    ) -> None:
        """Negative: each invalid row is refused by the named constraint."""
        with pytest.raises(IntegrityError, match=constraint):
            write(seeded)

    def test_year_end_in_the_start_year_is_allowed(self, seeded: Session) -> None:
        """Positive: start 2020-03, end 2020 (year precision) is a valid period."""
        seeded.execute(insert(tables.Role).values(_role(
            start_date=date(2020, 3, 1), start_precision="month",
            end_date=date(2020, 1, 1), end_precision="year")))
        assert seeded.get(tables.Role, "r09") is not None

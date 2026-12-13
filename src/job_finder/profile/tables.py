"""job_finder/profile/tables.py — Tables of the master profile.

One table per entity of :mod:`job_finder.profile.model`, plus one per set of
text variants and per many-to-many link (docs/profile_model.md §5). Columns
typed with a model enum get a CHECK listing its values (see
:mod:`job_finder.db.base`); ID and code formats use the model's patterns.

Two rules span tables and are enforced by triggers in the migration:

- rows of ``role``, ``item`` and ``skill`` are never deleted; setting
  ``retired_at`` retires them, so their IDs are never reused;
- a ``concept`` skill has no evidence links and at least one narrower skill
  (checked at commit).

A period is stored as the first day of each end plus its precision (``year``
or ``month``). ``position`` columns keep the authoring order of lists.

Each owner reaches its parts through relationships. Child collections
(texts, links, labels, refs, outgoing relations, evidence) are owned by
their parent: removing one from the collection deletes the row. Roles, items
and skills are never in a delete cascade; they are retired.
"""

from datetime import date, datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, and_
from sqlalchemy.orm import Mapped, declared_attr, mapped_column, relationship

from job_finder.common.types import SHA256_PATTERN, Lang
from job_finder.db.base import Base, one_of
from job_finder.profile.ids import ITEM_ID_PATTERN, ROLE_ID_PATTERN, SKILL_ID_PATTERN
from job_finder.profile.model import (
    CefrLevel,
    ItemKind,
    Origin,
    Precision,
    RelationType,
    RoleKind,
    SkillKind,
    Texts,
    TextStatus,
    Vocabulary,
    Weight,
)
from job_finder.profile.model.basics import COUNTRY_CODE_PATTERN, LANGUAGE_CODE_PATTERN

#: The single row id of ``basics``.
BASICS_ID = 1

#: Owned child collections: saved with the parent, deleted when removed.
_OWNED = "all, delete-orphan"


def _matches(column: str, pattern: str, name: str) -> CheckConstraint:
    return CheckConstraint(f"{column} ~ '{pattern}'", name=name)


def _date_checks(prefix: str) -> tuple[CheckConstraint, ...]:
    """Checks for a ``<prefix>_date`` + ``<prefix>_precision`` column pair."""
    day, precision = f"{prefix}_date", f"{prefix}_precision"
    return (
        CheckConstraint(f"({day} IS NULL) = ({precision} IS NULL)",
                        name=f"{prefix}_precision_set"),
        CheckConstraint(
            f"EXTRACT(DAY FROM {day}) = 1 AND "
            f"({precision} = '{Precision.MONTH}' OR EXTRACT(MONTH FROM {day}) = 1)",
            name=f"{prefix}_first_day",
        ),
    )


def _end_after_start() -> CheckConstraint:
    """The end is not before the start; a year-precise end covers its year."""
    return CheckConstraint(
        "end_date IS NULL OR start_date IS NULL OR end_date >= start_date OR "
        f"(end_precision = '{Precision.YEAR}' AND "
        "EXTRACT(YEAR FROM end_date) >= EXTRACT(YEAR FROM start_date))",
        name="end_after_start",
    )


def _period_checks() -> tuple[CheckConstraint, ...]:
    return (*_date_checks("start"), *_date_checks("end"), _end_after_start())


class TextVariant(Base):
    """One language's text of an owner: the columns every text table shares.

    The EN text is the source; every other language is a translation that
    records the hash of the EN text it was made from. Concrete tables add
    their owner key and content columns.
    """

    __abstract__ = True

    lang: Mapped[Lang] = mapped_column(primary_key=True)
    status: Mapped[TextStatus]
    source_hash: Mapped[str | None]

    @declared_attr.directive
    def __table_args__(cls) -> tuple[Any, ...]:
        """The text rules, plus the table's own content checks."""
        return (
            CheckConstraint(
                f"(lang = '{Texts.SOURCE}') = (status = '{TextStatus.SOURCE}')",
                name="source_is_en",
            ),
            CheckConstraint(
                f"(status = '{TextStatus.SOURCE}') = (source_hash IS NULL)",
                name="variant_has_hash",
            ),
            _matches("source_hash", SHA256_PATTERN, "hash_format"),
            *cls.content_checks(),
        )

    @classmethod
    def content_checks(cls) -> tuple[CheckConstraint, ...]:
        """Checks on the content columns; none unless a table adds some."""
        return ()


class Basics(Base):
    """The profile header; exactly one row, with ``id`` 1."""

    __tablename__ = "basics"
    __table_args__ = (
        CheckConstraint(f"id = {BASICS_ID}", name="single_row"),
        _matches("country_code", COUNTRY_CODE_PATTERN, "country_code"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    full_name: Mapped[str]
    email: Mapped[str | None]
    phone: Mapped[str | None]
    address: Mapped[str | None]
    city: Mapped[str | None]
    country_code: Mapped[str | None] = mapped_column(String(2))

    texts: Mapped[list[BasicsText]] = relationship(cascade=_OWNED)
    links: Mapped[list[BasicsLink]] = relationship(
        cascade=_OWNED, order_by="BasicsLink.position"
    )


class BasicsText(TextVariant):
    """Headline and summary of the header, per language."""

    __tablename__ = "basics_text"

    basics_id: Mapped[int] = mapped_column(
        ForeignKey("basics.id"), primary_key=True, sort_order=-1
    )
    headline: Mapped[str | None]
    summary: Mapped[str | None]


class BasicsLink(Base):
    """A link shown in the header: GitHub, LinkedIn, a portfolio."""

    __tablename__ = "basics_link"

    basics_id: Mapped[int] = mapped_column(ForeignKey("basics.id"), primary_key=True)
    network: Mapped[str] = mapped_column(primary_key=True)
    url: Mapped[str]
    position: Mapped[int]


class Role(Base):
    """A job, degree programme or volunteer engagement: where, when, as what."""

    __tablename__ = "role"
    __table_args__ = (
        _matches("id", ROLE_ID_PATTERN, "id_format"),
        *_period_checks(),
    )

    id: Mapped[str] = mapped_column(primary_key=True)
    position: Mapped[int]
    kind: Mapped[RoleKind]
    organisation: Mapped[str]
    location: Mapped[str | None]
    start_date: Mapped[date]
    start_precision: Mapped[Precision]
    #: ``None``: the role is current.
    end_date: Mapped[date | None]
    end_precision: Mapped[Precision | None]
    employment_type: Mapped[str | None]
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    texts: Mapped[list[RoleText]] = relationship(cascade=_OWNED)
    #: The role's live items, in order. Read-only: an item joins or leaves a
    #: role through its ``role_id``, so retiring one never detaches it.
    items: Mapped[list[Item]] = relationship(
        primaryjoin=lambda: and_(Role.id == Item.role_id, Item.retired_at.is_(None)),
        order_by=lambda: Item.position,
        viewonly=True,
    )


class RoleText(TextVariant):
    """Title (job title or degree) and summary of a role, per language."""

    __tablename__ = "role_text"

    role_id: Mapped[str] = mapped_column(
        ForeignKey("role.id"), primary_key=True, sort_order=-1
    )
    title: Mapped[str]
    summary: Mapped[str | None]


class Item(Base):
    """One claim: the unit of evidence that matching cites."""

    __tablename__ = "item"
    __table_args__ = (
        _matches("id", ITEM_ID_PATTERN, "id_format"),
        # An item in a role inherits its dates; a standalone item needs its own.
        CheckConstraint("role_id IS NOT NULL OR start_date IS NOT NULL",
                        name="standalone_has_start"),
        *_period_checks(),
    )

    id: Mapped[str] = mapped_column(primary_key=True)
    #: ``None``: a standalone item (side project, certificate, ...).
    role_id: Mapped[str | None] = mapped_column(ForeignKey("role.id"), index=True)
    position: Mapped[int]
    kind: Mapped[ItemKind]
    #: Issuer or publisher, for certificates, courses and publications.
    organisation: Mapped[str | None]
    start_date: Mapped[date | None]
    start_precision: Mapped[Precision | None]
    end_date: Mapped[date | None]
    end_precision: Mapped[Precision | None]
    url: Mapped[str | None]
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    texts: Mapped[list[ItemText]] = relationship(cascade=_OWNED)
    skills: Mapped[list[ItemSkill]] = relationship(
        cascade=_OWNED, order_by="ItemSkill.position"
    )


class ItemText(TextVariant):
    """Title and text of an item, per language."""

    __tablename__ = "item_text"

    item_id: Mapped[str] = mapped_column(
        ForeignKey("item.id"), primary_key=True, sort_order=-1
    )
    title: Mapped[str | None]
    text: Mapped[str | None]

    @classmethod
    def content_checks(cls) -> tuple[CheckConstraint, ...]:
        """An item text has a title, a text, or both."""
        return (
            CheckConstraint("title IS NOT NULL OR text IS NOT NULL", name="not_empty"),
        )


class Skill(Base):
    """A vocabulary entry, named the way postings name it; not a claim."""

    __tablename__ = "skill"
    __table_args__ = (_matches("id", SKILL_ID_PATTERN, "id_format"),)

    id: Mapped[str] = mapped_column(primary_key=True)
    position: Mapped[int]
    name: Mapped[str]
    kind: Mapped[SkillKind]
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    labels: Mapped[list[SkillLabel]] = relationship(
        cascade=_OWNED, order_by="SkillLabel.position"
    )
    refs: Mapped[list[SkillRef]] = relationship(cascade=_OWNED)
    #: The edges stored with this skill as ``from_skill``, in order.
    relations: Mapped[list[SkillRelation]] = relationship(
        cascade=_OWNED,
        foreign_keys=lambda: [SkillRelation.from_skill],
        order_by=lambda: (SkillRelation.position, SkillRelation.to_skill),
    )


class SkillLabel(Base):
    """An alias or translation that recognises a skill in posting text."""

    __tablename__ = "skill_label"
    __table_args__ = (
        CheckConstraint(f"source <> '{Origin.COOCCURRENCE}'", name="not_computed"),
    )

    skill_id: Mapped[str] = mapped_column(ForeignKey("skill.id"), primary_key=True)
    lang: Mapped[Lang] = mapped_column(primary_key=True)
    label: Mapped[str] = mapped_column(primary_key=True)
    source: Mapped[Origin]
    #: Order among the skill's labels in ``lang``.
    position: Mapped[int]


class SkillRef(Base):
    """The same skill in an outside vocabulary: a tag name, QID or URI."""

    __tablename__ = "skill_ref"

    skill_id: Mapped[str] = mapped_column(ForeignKey("skill.id"), primary_key=True)
    source: Mapped[Vocabulary] = mapped_column(primary_key=True)
    ref: Mapped[str]
    #: The entry's name in the source, so a person can check the link.
    label: Mapped[str | None]


class ItemSkill(Base):
    """Evidence link: an item demonstrates a skill, as core or supporting."""

    __tablename__ = "item_skill"

    item_id: Mapped[str] = mapped_column(ForeignKey("item.id"), primary_key=True)
    skill_id: Mapped[str] = mapped_column(
        ForeignKey("skill.id"), primary_key=True, index=True
    )
    weight: Mapped[Weight]
    position: Mapped[int]


class SkillRelation(Base):
    """A typed edge between skills.

    ``broader`` points from the narrower skill to the broader one. Symmetric
    types (``related``, ``alternative``) are stored once, with
    ``from_skill < to_skill``.
    """

    __tablename__ = "skill_relation"
    __table_args__ = (
        CheckConstraint("from_skill <> to_skill", name="no_self_edge"),
        CheckConstraint(
            f"NOT ({one_of('type', [t.value for t in RelationType if t.symmetric])})"
            " OR from_skill < to_skill",
            name="symmetric_order",
        ),
        CheckConstraint("weight IS NULL OR weight >= 0", name="weight_not_negative"),
    )

    from_skill: Mapped[str] = mapped_column(ForeignKey("skill.id"), primary_key=True)
    to_skill: Mapped[str] = mapped_column(
        ForeignKey("skill.id"), primary_key=True, index=True
    )
    type: Mapped[RelationType] = mapped_column(primary_key=True)
    source: Mapped[Origin]
    #: Strength of a computed edge (co-occurrence); ``None`` for authored ones.
    weight: Mapped[float | None]
    #: Order among the edges listed under ``from_skill``.
    position: Mapped[int]


class SpokenLanguage(Base):
    """A language the user speaks and their level, optionally with a certificate."""

    __tablename__ = "spoken_language"
    __table_args__ = (_matches("code", LANGUAGE_CODE_PATTERN, "code_format"),)

    code: Mapped[str] = mapped_column(primary_key=True)
    level: Mapped[CefrLevel]
    #: Detail the level can't hold, e.g. "fluent speaking, basic writing".
    note: Mapped[str | None]
    #: The certificate item that backs the level.
    certificate: Mapped[str | None] = mapped_column(
        "certificate_item_id", ForeignKey("item.id")
    )
    position: Mapped[int]

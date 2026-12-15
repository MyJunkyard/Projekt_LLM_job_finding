"""job_finder/profile/repository.py — Store the profile in Postgres and read it back.

Postgres is the profile's source of truth. This module maps between the
tables (:mod:`job_finder.profile.tables`) and the model
(:class:`~job_finder.profile.model.MasterProfile`), and nothing else: it
knows nothing about files or about what changed.

- :func:`read_profile` reads the live profile (retired entries left out).
- :func:`load_state` reads it together with every ID the database has used,
  which an import needs to number new entries and refuse retired IDs.
- :func:`write_profile` makes the database hold a given profile, in the
  caller's transaction.

Plain fields map by name: a model field and a column attribute with the same
name carry the same value. So a new plain field needs only the model field,
the column and a migration. Periods, texts, nested lists and ``position``
are mapped explicitly below.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from pydantic import BaseModel
from sqlalchemy import delete, func, inspect, select
from sqlalchemy.orm import Session, selectinload

from job_finder.db.base import Base
from job_finder.profile import tables
from job_finder.profile.ids import KnownIds
from job_finder.profile.model import (
    Basics,
    BasicsText,
    Item,
    ItemText,
    Label,
    Link,
    MasterProfile,
    PartialDate,
    Period,
    Precision,
    Ref,
    Relation,
    Role,
    RoleText,
    Skill,
    SpokenLanguage,
    Text,
    Texts,
)

#: The tables whose rows are retired, never deleted.
type _Retirable = tables.Role | tables.Item | tables.Skill


class EmptyProfileError(LookupError):
    """The database holds no profile yet."""


@dataclass(frozen=True)
class StoredState:
    """What the database holds: the live profile and every ID it has used."""

    #: The live profile; ``None`` before the first import.
    profile: MasterProfile | None
    known: KnownIds


# --- Field mapping ------------------------------------------------------------


def _column_keys(row_type: type[Base]) -> list[str]:
    return list(inspect(row_type).column_attrs.keys())


def _columns(row_type: type[Base], model: BaseModel) -> dict[str, Any]:
    """The model's fields that are columns of ``row_type``, by name."""
    keys = _column_keys(row_type)
    return {name: value for name, value in model if name in keys}


def _fields(row: Base, model_type: type[BaseModel]) -> dict[str, Any]:
    """The row's column values that are fields of ``model_type``, by name."""
    keys = _column_keys(type(row))
    return {name: getattr(row, name) for name in model_type.model_fields
            if name in keys}


def _period_columns(period: Period | None) -> dict[str, Any]:
    start = period.start if period else None
    end = period.end if period else None
    return {
        "start_date": _first_day(start),
        "start_precision": start.precision if start else None,
        "end_date": _first_day(end),
        "end_precision": end.precision if end else None,
    }


def _first_day(value: PartialDate | None) -> date | None:
    return None if value is None else date(*value.first_month(), 1)


def _partial(day: date | None, precision: Precision | None) -> PartialDate | None:
    if day is None or precision is None:
        return None
    return PartialDate(day.year, day.month if precision is Precision.MONTH else None)


def _period(row: tables.Role | tables.Item) -> Period | None:
    start = _partial(row.start_date, row.start_precision)
    if start is None:
        return None
    return Period(start=start, end=_partial(row.end_date, row.end_precision))


def _text_rows[R: tables.TextVariant](
    row_type: type[R], texts: Texts[Any]
) -> list[R]:
    return [row_type(lang=lang, **_columns(row_type, text))
            for lang, text in texts.items()]


def _texts(
    rows: Sequence[tables.TextVariant], text_type: type[Text]
) -> dict[str, Any]:
    return {row.lang: _fields(row, text_type) for row in rows}


# --- Reading ------------------------------------------------------------------


def read_profile(session: Session) -> MasterProfile:
    """Read the live profile.

    Raises:
        EmptyProfileError: If nothing has been imported yet.
    """
    profile = _read(session)
    if profile is None:
        raise EmptyProfileError(
            "the profile is empty; load one with `python -m job_finder profile "
            "import PATH`"
        )
    return profile


def read_known_ids(session: Session) -> KnownIds:
    """Read every role, item and skill ID the database has used."""
    states = {
        row_type: dict(session.execute(select(row_type.id, row_type.retired_at)).all())
        for row_type in (tables.Role, tables.Item, tables.Skill)
    }

    def retired(row_type: type[_Retirable]) -> frozenset[str]:
        return frozenset(i for i, at in states[row_type].items() if at is not None)

    return KnownIds(
        roles=frozenset(states[tables.Role]),
        items=frozenset(states[tables.Item]),
        retired_roles=retired(tables.Role),
        retired_items=retired(tables.Item),
        retired_skills=retired(tables.Skill),
    )


def load_state(session: Session) -> StoredState:
    """Read the live profile (if any) and every ID the database has used."""
    return StoredState(profile=_read(session), known=read_known_ids(session))


def _read(session: Session) -> MasterProfile | None:
    basics = session.get(tables.Basics, tables.BASICS_ID)
    if basics is None:
        return None
    roles = session.scalars(
        select(tables.Role)
        .where(tables.Role.retired_at.is_(None))
        .order_by(tables.Role.position)
        .options(selectinload(tables.Role.texts),
                 selectinload(tables.Role.items).selectinload(tables.Item.texts),
                 selectinload(tables.Role.items).selectinload(tables.Item.skills))
    )
    standalone = session.scalars(
        select(tables.Item)
        .where(tables.Item.role_id.is_(None), tables.Item.retired_at.is_(None))
        .order_by(tables.Item.position)
        .options(selectinload(tables.Item.texts), selectinload(tables.Item.skills))
    )
    skills = session.scalars(
        select(tables.Skill)
        .where(tables.Skill.retired_at.is_(None))
        .order_by(tables.Skill.position)
        .options(selectinload(tables.Skill.labels), selectinload(tables.Skill.refs),
                 selectinload(tables.Skill.relations))
    )
    languages = session.scalars(
        select(tables.SpokenLanguage).order_by(tables.SpokenLanguage.position)
    )
    return MasterProfile.model_validate({
        "basics": _basics(basics),
        "roles": [_role(row) for row in roles],
        "items": [_item(row) for row in standalone],
        "skills": [_skill(row) for row in skills],
        "languages": [_fields(row, SpokenLanguage) for row in languages],
    })


def _basics(row: tables.Basics) -> dict[str, Any]:
    return _fields(row, Basics) | {
        "links": [_fields(link, Link) for link in row.links],
        "texts": _texts(row.texts, BasicsText),
    }


def _role(row: tables.Role) -> dict[str, Any]:
    return _fields(row, Role) | {
        "period": _period(row),
        "texts": _texts(row.texts, RoleText),
        "items": [_item(item) for item in row.items],
    }


def _item(row: tables.Item) -> dict[str, Any]:
    return _fields(row, Item) | {
        "period": _period(row),
        "texts": _texts(row.texts, ItemText),
        "skills": {link.skill_id: link.weight for link in row.skills},
    }


def _skill(row: tables.Skill) -> dict[str, Any]:
    labels: dict[str, list[dict[str, Any]]] = {}
    for label in row.labels:
        labels.setdefault(label.lang, []).append(_fields(label, Label))
    return _fields(row, Skill) | {
        "labels": labels,
        "refs": {ref.source: _fields(ref, Ref) for ref in row.refs},
        "relations": [_fields(edge, Relation) | {"skill": edge.to_skill}
                      for edge in row.relations],
    }


# --- Writing ------------------------------------------------------------------


def write_profile(session: Session, profile: MasterProfile) -> None:
    """Make the database hold ``profile``, in the session's transaction.

    Roles, items and skills are updated in place or added; the ones not in
    ``profile`` are retired (their rows and IDs stay). Everything they own
    (texts, labels, refs, relations, evidence) and the header and languages
    are replaced. Plan the import first
    (:func:`job_finder.profile.changes.plan_import`): it refuses a retired ID
    with a message for the user; here it is only an error. The caller
    commits; the rule that a concept skill has a narrower skill is checked
    then.

    The writes go in three steps, which the database triggers need:

    1. Clear what every role, item and skill owns, so no evidence is left on
       a skill that turns into a concept.
    2. Update, add or retire the roles, skills and items.
    3. Add what they own, the header and the languages.

    Raises:
        ValueError: If ``profile`` holds the ID of a retired role, item or
            skill. The session holds part of the writes; roll it back.
    """
    rows = _StoredRows.load(session)
    _clear_owned(session, rows)
    _write_entries(session, rows, profile)
    _write_owned(session, rows, profile)
    # Read-only relationships (a role's live items) were loaded before the
    # writes; read them again next time.
    session.expire_all()


@dataclass(frozen=True)
class _StoredRows:
    """Every role, item and skill row, retired ones too, and the header row."""

    roles: dict[str, tables.Role]
    items: dict[str, tables.Item]
    skills: dict[str, tables.Skill]
    basics: tables.Basics | None

    @classmethod
    def load(cls, session: Session) -> _StoredRows:
        return cls(
            roles=_all(session, tables.Role, tables.Role.texts),
            items=_all(session, tables.Item, tables.Item.texts, tables.Item.skills),
            skills=_all(session, tables.Skill, tables.Skill.labels,
                        tables.Skill.refs, tables.Skill.relations),
            basics=session.get(tables.Basics, tables.BASICS_ID),
        )


def _all[R: _Retirable](
    session: Session, row_type: type[R], *owned: Any
) -> dict[str, R]:
    """Every row of a retirable table, with what it owns loaded."""
    query = select(row_type).options(*(selectinload(part) for part in owned))
    return {row.id: row for row in session.scalars(query)}


def _clear_owned(session: Session, rows: _StoredRows) -> None:
    """Step 1: delete what every row owns, and the languages."""
    for role in rows.roles.values():
        role.texts.clear()
    for item in rows.items.values():
        item.texts.clear()
        item.skills.clear()
    for skill in rows.skills.values():
        skill.labels.clear()
        skill.refs.clear()
        skill.relations.clear()
    if rows.basics is not None:
        rows.basics.texts.clear()
        rows.basics.links.clear()
    session.execute(delete(tables.SpokenLanguage))
    session.flush()


def _write_entries(session: Session, rows: _StoredRows, profile: MasterProfile) -> None:
    """Step 2: update or add roles, skills and items; retire the missing ones."""
    for position, skill in enumerate(profile.skills):
        _upsert(session, rows.skills, tables.Skill, skill, position=position)
    for position, role in enumerate(profile.roles):
        _upsert(session, rows.roles, tables.Role, role, position=position,
                **_period_columns(role.period))
    session.flush()  # items refer to their roles
    groups = [(role.id, role.items) for role in profile.roles]
    for role_id, group in [*groups, (None, profile.items)]:
        for position, item in enumerate(group):
            _upsert(session, rows.items, tables.Item, item, role_id=role_id,
                    position=position, **_period_columns(item.period))
    _retire_missing(rows.roles, {role.id for role in profile.roles})
    _retire_missing(rows.items, {item.id for _, item in profile.all_items()})
    _retire_missing(rows.skills, {skill.id for skill in profile.skills})
    session.flush()


def _upsert[R: _Retirable](
    session: Session,
    rows: dict[str, R],
    row_type: type[R],
    model: BaseModel,
    **columns: Any,
) -> None:
    """Set a row's columns from the model, adding the row if it is new.

    Raises:
        ValueError: If the row is retired; retired rows are never written.
    """
    values = _columns(row_type, model) | columns
    row = rows.get(values["id"])
    if row is None:
        row = rows[values["id"]] = row_type(**values)
        session.add(row)
        return
    if row.retired_at is not None:
        raise ValueError(
            f"{row_type.__tablename__} {row.id} is retired and can't be written "
            "again; plan the import first, which refuses retired IDs"
        )
    for name, value in values.items():
        setattr(row, name, value)


def _retire_missing(rows: Mapping[str, _Retirable], live: set[str]) -> None:
    """Retire the rows whose ID is not in ``live``; retired ones stay as they are."""
    for entry_id, row in rows.items():
        if entry_id not in live and row.retired_at is None:
            row.retired_at = func.now()


def _write_owned(session: Session, rows: _StoredRows, profile: MasterProfile) -> None:
    """Step 3: add the header, what each entry owns, and the languages."""
    basics = rows.basics
    if basics is None:
        basics = tables.Basics(id=tables.BASICS_ID)
        session.add(basics)
    for name, value in _columns(tables.Basics, profile.basics).items():
        setattr(basics, name, value)
    basics.texts = _text_rows(tables.BasicsText, profile.basics.texts)
    basics.links = [
        tables.BasicsLink(position=position, **_columns(tables.BasicsLink, link))
        for position, link in enumerate(profile.basics.links)
    ]
    for role in profile.roles:
        rows.roles[role.id].texts = _text_rows(tables.RoleText, role.texts)
    for _, item in profile.all_items():
        _write_item_parts(rows.items[item.id], item)
    for skill in profile.skills:
        _write_skill_parts(rows.skills[skill.id], skill)
    session.add_all(
        tables.SpokenLanguage(position=position,
                              **_columns(tables.SpokenLanguage, language))
        for position, language in enumerate(profile.languages)
    )
    session.flush()


def _write_item_parts(row: tables.Item, item: Item) -> None:
    row.texts = _text_rows(tables.ItemText, item.texts)
    row.skills = [
        tables.ItemSkill(skill_id=skill_id, weight=weight, position=position)
        for position, (skill_id, weight) in enumerate(item.skills.items())
    ]


def _write_skill_parts(row: tables.Skill, skill: Skill) -> None:
    # The model keeps a symmetric edge under the skill whose ID sorts first,
    # which is the stored order, so every edge belongs to its own skill.
    row.labels = [
        tables.SkillLabel(lang=lang, position=position,
                          **_columns(tables.SkillLabel, label))
        for lang, labels in skill.labels.items()
        for position, label in enumerate(labels)
    ]
    row.refs = [
        tables.SkillRef(source=source, **_columns(tables.SkillRef, ref))
        for source, ref in skill.refs.items()
    ]
    row.relations = [
        tables.SkillRelation(to_skill=relation.skill, position=position,
                             **_columns(tables.SkillRelation, relation))
        for position, relation in enumerate(skill.relations)
    ]

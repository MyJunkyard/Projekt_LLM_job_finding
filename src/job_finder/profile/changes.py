"""job_finder/profile/changes.py — What an import would change, without the database.

:func:`plan_import` compares the profile being imported with the one stored
and returns an :class:`ImportPlan`: the profile to write (with every new
translation's ``source_hash`` filled in), the list of :class:`Change` entries
to show before writing, and the stale translations to warn about. It refuses
a profile that brings back a retired ID. Everything here is pure: the caller
reads the stored state (:mod:`job_finder.profile.repository`) and writes the
plan.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from job_finder.profile.ids import KnownIds
from job_finder.profile.model import MasterProfile, StaleText


class ProfileImportError(ValueError):
    """The profile conflicts with the stored one, e.g. it reuses a retired ID."""


class Entity(StrEnum):
    """A part of the profile that an import adds, changes or takes away."""

    BASICS = "basics"
    ROLE = "role"
    ITEM = "item"
    SKILL = "skill"
    LANGUAGE = "language"

    @property
    def retirable(self) -> bool:
        """True if leaving it out retires it instead of removing it."""
        return self in (Entity.ROLE, Entity.ITEM, Entity.SKILL)


class Action(StrEnum):
    """What an import does to one entry."""

    ADD = "add"
    CHANGE = "change"
    #: Kept in the database, left out of the profile; its ID stays taken.
    RETIRE = "retire"
    REMOVE = "remove"


@dataclass(frozen=True)
class Change:
    """One entry of an import plan."""

    entity: Entity
    #: The entry's ID; empty for the basics.
    key: str
    action: Action
    #: Top-level fields that differ, for a change.
    fields: tuple[str, ...] = ()

    def describe(self) -> str:
        """Return a one-line description, e.g. ``change item i007: skills``."""
        name = f"{self.entity} {self.key}".strip()
        if self.action is Action.CHANGE:
            return f"change {name}: {', '.join(self.fields)}"
        return f"{self.action} {name}"


@dataclass(frozen=True)
class ImportPlan:
    """What an import will write, and what it will change."""

    #: The profile to write: new translations carry their source hash.
    profile: MasterProfile
    changes: tuple[Change, ...]
    #: Translations made from an older English text.
    stale: tuple[StaleText, ...]
    #: Role and item IDs given to new entries, to write back into the file.
    new_ids: tuple[str, ...] = ()


def plan_import(
    current: MasterProfile | None,
    new: MasterProfile,
    known: KnownIds,
    new_ids: tuple[str, ...] = (),
) -> ImportPlan:
    """Plan writing ``new`` over ``current``.

    Args:
        current: The stored live profile; ``None`` if nothing is stored yet.
        new: The profile to import, with every ID assigned.
        known: The IDs the database has used, live and retired.
        new_ids: The IDs that were assigned to new entries of ``new``.

    Returns:
        The plan.

    Raises:
        ProfileImportError: If ``new`` uses a retired role, item or skill ID.
    """
    check_not_retired(new, known)
    planned = new.with_source_hashes()
    return ImportPlan(
        profile=planned,
        changes=diff(current, planned),
        stale=planned.stale_texts(),
        new_ids=new_ids,
    )


def check_not_retired(profile: MasterProfile, known: KnownIds) -> None:
    """Refuse a profile that uses a retired ID.

    Raises:
        ProfileImportError: Naming the first retired ID found.
    """
    used = (
        (Entity.ROLE, known.retired_roles, (role.id for role in profile.roles)),
        (Entity.ITEM, known.retired_items,
         (item.id for _, item in profile.all_items())),
        (Entity.SKILL, known.retired_skills, (skill.id for skill in profile.skills)),
    )
    for entity, retired, ids in used:
        for entry_id in ids:
            if entry_id in retired:
                how = "with a new id" if entity is Entity.SKILL else "without an id"
                raise ProfileImportError(
                    f"{entity} {entry_id} is retired, and IDs are never reused; "
                    f"add it as a new {entity} {how}"
                )


def diff(current: MasterProfile | None, new: MasterProfile) -> tuple[Change, ...]:
    """List the entries that ``new`` adds, changes or leaves out.

    A change lists the top-level fields that differ; a moved entry
    (another position or role) counts as changed.
    """
    before = _entries(current) if current is not None else {}
    after = _entries(new)
    return (*_added_or_changed(before, after), *_left_out(before, after))


def _added_or_changed(
    before: dict[tuple[Entity, str], dict[str, Any]],
    after: dict[tuple[Entity, str], dict[str, Any]],
) -> Iterator[Change]:
    for (entity, key), new in after.items():
        old = before.get((entity, key))
        if old is None:
            yield Change(entity, key, Action.ADD)
        elif old != new:
            fields = tuple(name for name in new if old.get(name) != new[name])
            yield Change(entity, key, Action.CHANGE, fields)


def _left_out(
    before: dict[tuple[Entity, str], dict[str, Any]],
    after: dict[tuple[Entity, str], dict[str, Any]],
) -> Iterator[Change]:
    for entity, key in before:
        if (entity, key) not in after:
            yield Change(entity, key,
                         Action.RETIRE if entity.retirable else Action.REMOVE)


def _entries(profile: MasterProfile) -> dict[tuple[Entity, str], dict[str, Any]]:
    """Each entry of a profile as plain data, keyed by entity and ID."""
    entries: dict[tuple[Entity, str], dict[str, Any]] = {
        (Entity.BASICS, ""): profile.basics.model_dump(mode="json")
    }
    for position, role in enumerate(profile.roles):
        entries[(Entity.ROLE, role.id)] = role.model_dump(
            mode="json", exclude={"items"}
        ) | {"position": position}
    groups = [(role.id, role.items) for role in profile.roles]
    for role_id, items in [*groups, (None, profile.items)]:
        for position, item in enumerate(items):
            entries[(Entity.ITEM, item.id)] = item.model_dump(mode="json") | {
                "role": role_id, "position": position
            }
    for position, skill in enumerate(profile.skills):
        entries[(Entity.SKILL, skill.id)] = skill.model_dump(mode="json") | {
            "position": position
        }
    for position, language in enumerate(profile.languages):
        entries[(Entity.LANGUAGE, language.code)] = language.model_dump(
            mode="json"
        ) | {"position": position}
    return entries

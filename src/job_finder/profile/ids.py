"""job_finder/profile/ids.py — IDs of roles, items and skills, and assigning new ones.

Roles are ``r01``, ``r02``, …; items ``i001``, ``i002``, …; skills are
lowercase slugs chosen by hand (``fastapi``). An ID is never reused: a role,
item or skill that leaves the profile is retired, and its ID stays taken.

:class:`KnownIds` is what the database knows about IDs (every one ever used,
and which are retired); :class:`IdAllocator` hands out the next free role and
item numbers, so a new entry never gets the number of a retired one.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Annotated

from pydantic import StringConstraints

from job_finder.common.types import SLUG_PATTERN

#: Role IDs: ``r`` plus at least two digits.
ROLE_ID_PATTERN = r"^r[0-9]{2,}$"
#: Item IDs: ``i`` plus at least three digits.
ITEM_ID_PATTERN = r"^i[0-9]{3,}$"
#: Skill IDs: lowercase slugs.
SKILL_ID_PATTERN = SLUG_PATTERN

RoleId = Annotated[str, StringConstraints(pattern=ROLE_ID_PATTERN)]
ItemId = Annotated[str, StringConstraints(pattern=ITEM_ID_PATTERN)]
SkillId = Annotated[str, StringConstraints(pattern=SKILL_ID_PATTERN)]


@dataclass(frozen=True)
class KnownIds:
    """The IDs the database holds, live and retired.

    Attributes:
        roles: Every role ID ever used.
        items: Every item ID ever used.
        retired_roles: The retired subset of ``roles``.
        retired_items: The retired subset of ``items``.
        retired_skills: Retired skill IDs.
    """

    roles: frozenset[str] = frozenset()
    items: frozenset[str] = frozenset()
    retired_roles: frozenset[str] = frozenset()
    retired_items: frozenset[str] = frozenset()
    retired_skills: frozenset[str] = frozenset()


@dataclass
class _Counter:
    """The next number for one kind of ID."""

    prefix: str
    digits: int
    pattern: re.Pattern[str]
    next: int = 1

    def reserve(self, entry_id: str) -> None:
        if self.pattern.fullmatch(entry_id):
            self.next = max(self.next, int(entry_id[len(self.prefix):]) + 1)

    def take(self) -> str:
        entry_id = f"{self.prefix}{self.next:0{self.digits}d}"
        self.next += 1
        return entry_id


@dataclass
class IdAllocator:
    """Hands out new role and item IDs after every ID already taken.

    Reserve the IDs that exist (in the database and in the file being read)
    before taking new ones. New IDs count up from the highest reserved one.
    """

    _roles: _Counter = field(
        default_factory=lambda: _Counter("r", 2, re.compile(ROLE_ID_PATTERN))
    )
    _items: _Counter = field(
        default_factory=lambda: _Counter("i", 3, re.compile(ITEM_ID_PATTERN))
    )
    _assigned: list[str] = field(default_factory=list)

    @classmethod
    def after(cls, known: KnownIds) -> IdAllocator:
        """Return an allocator that skips every ID the database has used."""
        allocator = cls()
        allocator.reserve([*known.roles, *known.items])
        return allocator

    def reserve(self, ids: Iterable[str]) -> None:
        """Mark role and item IDs as taken; other strings are ignored."""
        for entry_id in ids:
            self._roles.reserve(entry_id)
            self._items.reserve(entry_id)

    def new_role_id(self) -> str:
        """Return the next free role ID."""
        return self._record(self._roles.take())

    def new_item_id(self) -> str:
        """Return the next free item ID."""
        return self._record(self._items.take())

    @property
    def assigned(self) -> tuple[str, ...]:
        """The IDs handed out so far, in order."""
        return tuple(self._assigned)

    def _record(self, entry_id: str) -> str:
        self._assigned.append(entry_id)
        return entry_id

"""job_finder/profile/model/experience.py — Roles and the items that are their evidence.

A :class:`Role` is where and when: a job, a degree programme, a volunteer
engagement. An :class:`Item` is one claim, the unit of evidence that matching
cites and tailoring selects: an achievement or responsibility bullet, or a
titled thing such as a project, thesis or certificate. Items sit in a role,
or stand alone (side projects, certificates, courses); each item links the
skills it shows, with a :class:`Weight`.
"""

from enum import StrEnum
from typing import Self

from pydantic import Field, model_validator

from job_finder.common.models import FrozenModel
from job_finder.common.types import NonEmpty
from job_finder.profile.ids import ItemId, RoleId, SkillId
from job_finder.profile.model.dates import Period
from job_finder.profile.model.texts import ItemText, RoleText, Texts


class RoleKind(StrEnum):
    """What kind of engagement a role is."""

    WORK = "work"
    EDUCATION = "education"
    VOLUNTEER = "volunteer"


class ItemKind(StrEnum):
    """What kind of claim an item is."""

    ACHIEVEMENT = "achievement"
    RESPONSIBILITY = "responsibility"
    PROJECT = "project"
    THESIS = "thesis"
    CERTIFICATE = "certificate"
    COURSE = "course"
    PUBLICATION = "publication"
    AWARD = "award"

    @property
    def is_bullet(self) -> bool:
        """True for a bullet (achievement, responsibility): it needs ``text``.

        Every other kind is a titled thing: it needs a ``title``, and its
        ``text`` is optional.
        """
        return self in (ItemKind.ACHIEVEMENT, ItemKind.RESPONSIBILITY)


class Weight(StrEnum):
    """How strongly an item shows a skill."""

    #: The item is about the skill.
    CORE = "core"
    #: The skill was used, but wasn't the point.
    SUPPORTING = "supporting"


class Item(FrozenModel):
    """One claim, with the skills it shows."""

    id: ItemId
    kind: ItemKind
    #: Issuer or publisher, for certificates, courses and publications.
    organisation: str | None = None
    #: Unset on an item in a role when it shares the role's period.
    period: Period | None = None
    url: str | None = None
    texts: Texts[ItemText]
    #: Evidence: skill ID → weight.
    skills: dict[SkillId, Weight] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _texts_fit_kind(self) -> Self:
        if not self.texts:
            raise ValueError(f"item {self.id}: needs an {Texts.SOURCE.value!r} text")
        for lang, text in self.texts.items():
            if self.kind.is_bullet:
                if text.text is None:
                    raise ValueError(f"item {self.id}: the {lang} text needs `text`")
            elif text.title is None:
                raise ValueError(f"item {self.id}: the {lang} text needs a `title`")
        return self


class Role(FrozenModel):
    """A job, degree programme or volunteer engagement, with its items."""

    id: RoleId
    kind: RoleKind
    organisation: NonEmpty
    location: str | None = None
    #: An ongoing period means the role is current.
    period: Period
    employment_type: str | None = None
    texts: Texts[RoleText]
    items: tuple[Item, ...] = ()

    @model_validator(mode="after")
    def _has_source_text(self) -> Self:
        if not self.texts:
            raise ValueError(f"role {self.id}: needs an {Texts.SOURCE.value!r} text")
        return self

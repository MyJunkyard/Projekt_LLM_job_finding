"""job_finder/profile/model/master.py — The whole master profile.

:class:`MasterProfile` is everything the user can claim, in one validated
value: header, roles with their items, standalone items, the skill vocabulary
and spoken languages. It owns the rules that span entities (unique IDs,
evidence points at real non-concept skills, a language certificate is an
item) and the lookups matching and tailoring need. How it is stored
(:mod:`job_finder.profile.repository`) and edited
(:mod:`job_finder.profile.yaml_file`) is not its concern.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, Self

from pydantic import Field, model_validator

from job_finder.common.models import FrozenModel, check_unique
from job_finder.common.types import Lang
from job_finder.profile.model.basics import Basics, SpokenLanguage
from job_finder.profile.model.experience import Item, Role
from job_finder.profile.model.skills import Skill, SkillVocabulary
from job_finder.profile.model.texts import Texts


@dataclass(frozen=True)
class StaleText:
    """A translation made from an older version of its English text."""

    #: ``basics``, ``role r03`` or ``item i007``.
    owner: str
    lang: Lang

    def __str__(self) -> str:
        """Return ``<owner>: <lang>``, e.g. ``item i007: de``."""
        return f"{self.owner}: {self.lang}"


class MasterProfile(FrozenModel):
    """The validated master profile."""

    basics: Basics
    roles: tuple[Role, ...] = ()
    #: Items that belong to no role: side projects, certificates, courses.
    items: tuple[Item, ...] = ()
    skills: SkillVocabulary = Field(default_factory=lambda: SkillVocabulary(()))
    languages: tuple[SpokenLanguage, ...] = ()

    @model_validator(mode="after")
    def _cross_entity_rules(self) -> Self:
        check_unique((role.id for role in self.roles), "role id")
        check_unique((item.id for _, item in self.all_items()), "item id")
        for item in self.items:
            if item.period is None:
                raise ValueError(f"standalone item {item.id}: needs a start date")
        for _, item in self.all_items():
            _check_evidence(item, self.skills)
        check_unique((language.code for language in self.languages), "language")
        item_ids = {item.id for _, item in self.all_items()}
        for language in self.languages:
            if language.certificate and language.certificate not in item_ids:
                raise ValueError(
                    f"language {language.code}: certificate {language.certificate} "
                    "is not an item of this profile"
                )
        return self

    def all_items(self) -> Iterator[tuple[Role | None, Item]]:
        """Yield every item with its role (``None`` for standalone items)."""
        for role in self.roles:
            for item in role.items:
                yield role, item
        for item in self.items:
            yield None, item

    def item(self, item_id: str) -> Item:
        """Return the item with this ID.

        Raises:
            KeyError: If there is no such item.
        """
        for _, item in self.all_items():
            if item.id == item_id:
                return item
        raise KeyError(item_id)

    def skill(self, skill_id: str) -> Skill:
        """Return the skill with this ID.

        Raises:
            KeyError: If there is no such skill.
        """
        skill = self.skills.get(skill_id)
        if skill is None:
            raise KeyError(skill_id)
        return skill

    def texts_by_owner(self) -> Iterator[tuple[str, Texts[Any]]]:
        """Yield every set of texts with its owner: ``basics``, ``role r01``, …."""
        yield "basics", self.basics.texts
        for role in self.roles:
            yield f"role {role.id}", role.texts
        for _, item in self.all_items():
            yield f"item {item.id}", item.texts

    def stale_texts(self) -> tuple[StaleText, ...]:
        """Return the translations made from an older English text."""
        return tuple(
            StaleText(owner, lang)
            for owner, texts in self.texts_by_owner()
            for lang in texts.stale()
        )

    def with_source_hashes(self) -> Self:
        """Return the profile with the current EN hash on every unhashed translation."""

        def item(entry: Item) -> Item:
            return entry.model_copy(update={"texts": entry.texts.with_source_hashes()})

        return self.model_copy(update={
            "basics": self.basics.model_copy(
                update={"texts": self.basics.texts.with_source_hashes()}
            ),
            "roles": tuple(
                role.model_copy(update={
                    "texts": role.texts.with_source_hashes(),
                    "items": tuple(item(entry) for entry in role.items),
                })
                for role in self.roles
            ),
            "items": tuple(item(entry) for entry in self.items),
        })


def _check_evidence(item: Item, skills: SkillVocabulary) -> None:
    for skill_id in item.skills:
        skill = skills.get(skill_id)
        if skill is None:
            raise ValueError(f"item {item.id}: skill {skill_id!r} is not in `skills`")
        if skill.kind.is_concept:
            raise ValueError(
                f"item {item.id}: skill {skill_id!r} is a concept; link one of its "
                "narrower skills instead"
            )


"""job_finder/profile/model/skills.py — The skill vocabulary and its relations.

A :class:`Skill` is a vocabulary entry named the way postings name it
(``fastapi``), not a claim: claims are items, which link to skills as
evidence. A skill has labels (aliases and translations that recognise it in
posting text), refs to the same entry in outside vocabularies, and typed
relations to other skills. :class:`SkillVocabulary` is the whole set and owns
the rules that span skills: known targets, no duplicate edges, every concept
has a narrower skill, no cycles of ``broader``. It also keeps each symmetric
edge in one place, under the skill whose ID sorts first, so a vocabulary has
one form however its edges were listed.
"""

from collections.abc import Iterable, Iterator
from enum import StrEnum
from typing import Any, Self

from pydantic import (
    ConfigDict,
    Field,
    PrivateAttr,
    RootModel,
    field_validator,
    model_validator,
)

from job_finder.common.models import FrozenModel, check_unique
from job_finder.common.types import Lang, NonEmpty
from job_finder.profile.ids import SkillId


class SkillKind(StrEnum):
    """What kind of thing a skill is."""

    LANGUAGE = "language"
    LIBRARY = "library"
    TOOL = "tool"
    PLATFORM = "platform"
    PRACTICE = "practice"
    DOMAIN = "domain"
    #: A pure group ("relational databases"): no item links to it directly,
    #: and at least one skill lists it as ``broader``.
    CONCEPT = "concept"

    @property
    def is_concept(self) -> bool:
        """True for a pure group, which can't carry evidence."""
        return self is SkillKind.CONCEPT


class RelationType(StrEnum):
    """How one skill relates to another."""

    #: From a narrower skill to a group it belongs to (``fastapi`` → a concept).
    BROADER = "broader"
    #: Often used together; no direction.
    RELATED = "related"
    #: Either would do the job; no direction.
    ALTERNATIVE = "alternative"

    @property
    def symmetric(self) -> bool:
        """True if the relation has no direction (stored once per pair)."""
        return self is not RelationType.BROADER


class Vocabulary(StrEnum):
    """An outside vocabulary a skill can point to."""

    STACKOVERFLOW = "stackoverflow"
    WIKIDATA = "wikidata"
    ESCO = "esco"
    LIGHTCAST = "lightcast"


class Origin(StrEnum):
    """Where a label or relation came from: the user, a vocabulary, or a count."""

    USER = "user"
    STACKOVERFLOW = "stackoverflow"
    WIKIDATA = "wikidata"
    ESCO = "esco"
    LIGHTCAST = "lightcast"
    #: Computed from how often two skills appear together; relations only.
    COOCCURRENCE = "cooccurrence"


class Label(FrozenModel):
    """An alias or translation that recognises a skill in posting text."""

    label: NonEmpty
    source: Origin = Origin.USER

    @field_validator("source")
    @classmethod
    def _not_computed(cls, source: Origin) -> Origin:
        if source is Origin.COOCCURRENCE:
            raise ValueError("a label can't come from cooccurrence")
        return source


class Ref(FrozenModel):
    """The skill in an outside vocabulary."""

    #: Tag name, Wikidata QID or ESCO URI.
    ref: NonEmpty
    #: The entry's name in the source, so a person can check the link.
    label: str | None = None


class Relation(FrozenModel):
    """A typed edge from the skill that lists it to ``skill``.

    In a :class:`SkillVocabulary`, a symmetric edge is listed under the skill
    whose ID sorts first (see :meth:`stored_ends`).
    """

    type: RelationType
    skill: SkillId
    source: Origin = Origin.USER
    #: Strength of a computed edge; unset for authored ones.
    weight: float | None = Field(default=None, ge=0)

    def stored_ends(self, from_skill: str) -> tuple[str, str]:
        """Return the edge's ends as stored: a symmetric pair smaller ID first."""
        ends = (from_skill, self.skill)
        return (min(ends), max(ends)) if self.type.symmetric else ends


def _by_type(relations: Iterable[Relation]) -> tuple[Relation, ...]:
    """Order relations by type (broader, related, alternative), stably."""
    order = list(RelationType)
    return tuple(sorted(relations, key=lambda edge: order.index(edge.type)))


class Skill(FrozenModel):
    """A vocabulary entry with its labels, outside refs and relations."""

    id: SkillId
    name: NonEmpty
    kind: SkillKind
    labels: dict[Lang, tuple[Label, ...]] = Field(default_factory=dict)
    refs: dict[Vocabulary, Ref] = Field(default_factory=dict)
    #: Ordered by type (broader, related, alternative), then as listed.
    relations: tuple[Relation, ...] = ()

    @field_validator("labels")
    @classmethod
    def _labels(
        cls, labels: dict[Lang, tuple[Label, ...]]
    ) -> dict[Lang, tuple[Label, ...]]:
        for lang, entries in labels.items():
            check_unique((entry.label for entry in entries), f"{lang} label")
        return {lang: labels[lang] for lang in Lang if lang in labels}

    @field_validator("refs")
    @classmethod
    def _refs(cls, refs: dict[Vocabulary, Ref]) -> dict[Vocabulary, Ref]:
        return {source: refs[source] for source in Vocabulary if source in refs}

    @field_validator("relations")
    @classmethod
    def _relations_by_type(
        cls, relations: tuple[Relation, ...]
    ) -> tuple[Relation, ...]:
        return _by_type(relations)

    @model_validator(mode="after")
    def _no_self_edge(self) -> Self:
        for edge in self.relations:
            if edge.skill == self.id:
                raise ValueError(
                    f"skill {self.id}: {edge.type} skill {edge.skill!r} is itself"
                )
        return self

    def targets(self, relation_type: RelationType) -> tuple[str, ...]:
        """Return the skills this one lists under ``relation_type``."""
        return tuple(
            edge.skill for edge in self.relations if edge.type == relation_type
        )


class SkillVocabulary(RootModel[tuple[Skill, ...]]):
    """Every skill of the profile, in authoring order.

    A symmetric edge (``related``, ``alternative``) may be listed under
    either of its skills; validation moves it under the skill whose ID sorts
    first, after that skill's own edges of the same type. So two vocabularies
    that differ only in where such an edge was listed are equal.
    """

    model_config = ConfigDict(frozen=True)

    _by_id: dict[str, Skill] = PrivateAttr(default_factory=dict)

    def model_post_init(self, context: Any, /) -> None:
        """Index the skills by ID."""
        self._by_id = {skill.id: skill for skill in self.root}

    @field_validator("root")
    @classmethod
    def _symmetric_edges_under_first_id(
        cls, skills: tuple[Skill, ...]
    ) -> tuple[Skill, ...]:
        ids = {skill.id for skill in skills}
        if len(ids) != len(skills):
            return skills  # the duplicate ID is reported by _graph_rules
        own: dict[str, list[Relation]] = {skill.id: [] for skill in skills}
        incoming: dict[str, list[Relation]] = {skill.id: [] for skill in skills}
        for skill in skills:
            for edge in skill.relations:
                first, _ = edge.stored_ends(skill.id)
                # An unknown target stays put, so _graph_rules reports it.
                if first == skill.id or first not in ids:
                    own[skill.id].append(edge)
                else:
                    incoming[first].append(
                        edge.model_copy(update={"skill": skill.id})
                    )
        if not any(incoming.values()):
            return skills
        return tuple(
            skill.model_copy(update={
                "relations": _by_type([*own[skill.id], *incoming[skill.id]])
            })
            for skill in skills
        )

    @model_validator(mode="after")
    def _graph_rules(self) -> Self:
        skills = {skill.id: skill for skill in self.root}
        check_unique((skill.id for skill in self.root), "skill id")
        has_narrower = _check_edges(skills)
        for skill in self.root:
            if skill.kind.is_concept and skill.id not in has_narrower:
                raise ValueError(
                    f"concept skill {skill.id} has no narrower skill; list it under "
                    "`broader` of at least one skill, or change its kind"
                )
        _check_no_broader_cycle(skills)
        return self

    def __len__(self) -> int:
        """Return the number of skills."""
        return len(self.root)

    def __iter__(self) -> Iterator[Skill]:  # type: ignore[override]
        """Iterate over the skills in authoring order."""
        return iter(self.root)

    def __contains__(self, skill_id: object) -> bool:
        """True if a skill with this ID exists."""
        return skill_id in self._by_id

    def get(self, skill_id: str) -> Skill | None:
        """Return the skill with this ID, or ``None``."""
        return self._by_id.get(skill_id)


def _check_edges(skills: dict[str, Skill]) -> set[str]:
    """Check that every edge has a known target and is listed once.

    Returns:
        The skills that are the broader end of at least one edge.
    """
    edges: set[tuple[str, str, RelationType]] = set()
    has_narrower: set[str] = set()
    for skill in skills.values():
        for edge in skill.relations:
            if edge.skill not in skills:
                raise ValueError(
                    f"skill {skill.id}: {edge.type} skill {edge.skill!r} is not in "
                    "`skills`"
                )
            key = (*edge.stored_ends(skill.id), edge.type)
            if key in edges:
                raise ValueError(
                    f"{edge.type} relation between {key[0]} and {key[1]} is listed "
                    "twice"
                )
            edges.add(key)
            if edge.type is RelationType.BROADER:
                has_narrower.add(edge.skill)
    return has_narrower


def _check_no_broader_cycle(skills: dict[str, Skill]) -> None:
    parents = {
        skill_id: skill.targets(RelationType.BROADER)
        for skill_id, skill in skills.items()
    }
    done: set[str] = set()

    def visit(skill_id: str, path: list[str]) -> None:
        if skill_id in path:
            cycle = " → ".join([*path[path.index(skill_id):], skill_id])
            raise ValueError(f"broader relations form a cycle: {cycle}")
        if skill_id in done:
            return
        for parent in parents[skill_id]:
            visit(parent, [*path, skill_id])
        done.add(skill_id)

    for skill_id in parents:
        visit(skill_id, [])

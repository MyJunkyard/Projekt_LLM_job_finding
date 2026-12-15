"""Unit tests for profile/model/skills.py — skills, relations, vocabulary rules."""

from typing import Any

import pytest
from pydantic import ValidationError

from job_finder.profile.model import (
    Label,
    Origin,
    Relation,
    RelationType,
    Skill,
    SkillKind,
    SkillVocabulary,
)


def _skill(skill_id: str, kind: str = "tool", **fields: Any) -> dict[str, Any]:
    return {"id": skill_id, "name": skill_id.title(), "kind": kind} | fields


def _edge(relation_type: str, target: str, **fields: Any) -> dict[str, Any]:
    return {"type": relation_type, "skill": target} | fields


def _vocabulary(*skills: dict[str, Any]) -> SkillVocabulary:
    return SkillVocabulary.model_validate(list(skills))


class TestValueSets:
    """Pins the behaviour carried by the enums."""

    def test_only_concept_is_a_group(self) -> None:
        """Positive: is_concept is true for exactly one kind."""
        assert [kind for kind in SkillKind if kind.is_concept] == [SkillKind.CONCEPT]

    def test_only_broader_has_a_direction(self) -> None:
        """Positive: related and alternative are symmetric."""
        assert {t for t in RelationType if t.symmetric} == {
            RelationType.RELATED, RelationType.ALTERNATIVE
        }

    def test_stored_ends(self) -> None:
        """Positive: a symmetric pair is stored smaller ID first; broader as listed."""
        related = Relation(type=RelationType.RELATED, skill="alpha")
        broader = Relation(type=RelationType.BROADER, skill="alpha")
        assert related.stored_ends("zeta") == ("alpha", "zeta")
        assert broader.stored_ends("zeta") == ("zeta", "alpha")


class TestSkill:
    """Pins one skill's own rules."""

    def test_labels_and_refs_in_fixed_order(self) -> None:
        """Positive: labels come out en, pl, de; refs in vocabulary order."""
        skill = Skill.model_validate(_skill(
            "statistics", labels={"de": [{"label": "Statistik"}],
                                  "en": [{"label": "stats"}]},
            refs={"wikidata": {"ref": "Q12483"},
                  "stackoverflow": {"ref": "statistics"}},
        ))
        assert list(skill.labels) == ["en", "de"]
        assert list(skill.refs) == ["stackoverflow", "wikidata"]

    def test_relations_ordered_by_type(self) -> None:
        """Positive: broader first, then related, then alternative, each as listed."""
        skill = Skill.model_validate(_skill("fastapi", relations=[
            _edge("alternative", "django"), _edge("related", "pydantic"),
            _edge("broader", "python-web"), _edge("related", "sqlalchemy"),
        ]))
        assert [(e.type, e.skill) for e in skill.relations] == [
            ("broader", "python-web"), ("related", "pydantic"),
            ("related", "sqlalchemy"), ("alternative", "django"),
        ]
        assert skill.targets(RelationType.RELATED) == ("pydantic", "sqlalchemy")

    @pytest.mark.parametrize(
        ("fields", "message"),
        [
            ({"relations": [_edge("related", "docker")]}, "is itself"),
            ({"labels": {"en": [{"label": "x"}, {"label": "x"}]}},
             "duplicate en label 'x'"),
            ({"labels": {"en": [{"label": "x", "source": "cooccurrence"}]}},
             "can't come from cooccurrence"),
            ({"relations": [_edge("related", "pydantic", weight=-1)]},
             "greater than or equal"),
            ({"refs": {"linkedin": {"ref": "x"}}}, "refs"),
        ],
    )
    def test_invalid(self, fields: dict[str, Any], message: str) -> None:
        """Negative: self edges, repeated labels, bad sources and weights fail."""
        with pytest.raises(ValidationError, match=message):
            Skill.model_validate(_skill("docker", **fields))

    def test_label_default_source_is_user(self) -> None:
        """Positive: a label without a source was written by the user."""
        assert Label(label="Postgres").source is Origin.USER


class TestSkillVocabulary:
    """Pins the rules that span skills, and lookups."""

    def test_lookup(self) -> None:
        """Positive: skills are found by ID; unknown IDs give None."""
        vocabulary = _vocabulary(_skill("python", "language"), _skill("docker"))
        assert "docker" in vocabulary and "java" not in vocabulary
        assert vocabulary.get("python") is not None
        assert vocabulary.get("java") is None
        assert [skill.id for skill in vocabulary] == ["python", "docker"]

    @pytest.mark.parametrize(
        ("skills", "message"),
        [
            ([_skill("docker"), _skill("docker")], "duplicate skill id 'docker'"),
            ([_skill("docker", relations=[_edge("related", "kubernetes")])],
             "'kubernetes' is not in `skills`"),
            ([_skill("zeta", relations=[_edge("related", "alpha")])],
             "'alpha' is not in `skills`"),
            ([_skill("a", relations=[_edge("alternative", "b")]),
              _skill("b", relations=[_edge("alternative", "a")])],
             "alternative relation between a and b is listed twice"),
            ([_skill("databases", "concept")],
             "concept skill databases has no narrower skill"),
            ([_skill("a", relations=[_edge("broader", "b")]),
              _skill("b", relations=[_edge("broader", "a")])], "cycle"),
        ],
    )
    def test_invalid(self, skills: list[dict[str, Any]], message: str) -> None:
        """Negative: each broken rule fails with a readable message."""
        with pytest.raises(ValidationError, match=message):
            _vocabulary(*skills)

    def test_symmetric_edge_moves_under_the_first_id(self) -> None:
        """Positive: an edge listed under the larger ID ends up under the smaller."""
        vocabulary = _vocabulary(
            _skill("alpha", relations=[_edge("alternative", "beta")]),
            _skill("zeta", relations=[_edge("related", "alpha"),
                                      _edge("broader", "alpha"),
                                      _edge("alternative", "alpha", weight=0.5)]),
            _skill("beta"),
        )
        alpha, zeta = vocabulary.get("alpha"), vocabulary.get("zeta")
        assert alpha is not None and zeta is not None
        assert [(e.type, e.skill, e.weight) for e in alpha.relations] == [
            ("related", "zeta", None), ("alternative", "beta", None),
            ("alternative", "zeta", 0.5),
        ]
        assert [(e.type, e.skill) for e in zeta.relations] == [("broader", "alpha")]

    def test_edges_already_under_the_first_id_are_kept_as_is(self) -> None:
        """Positive: a vocabulary already in stored form comes out unchanged."""
        skills = [_skill("alpha", relations=[_edge("related", "zeta")]), _skill("zeta")]
        vocabulary = _vocabulary(*skills)
        assert vocabulary.model_dump(mode="json", exclude_defaults=True) == skills

    def test_directed_edges_both_ways_are_not_duplicates(self) -> None:
        """Positive: a broader edge and a related edge on one pair are both kept."""
        vocabulary = _vocabulary(
            _skill("postgis", relations=[_edge("broader", "postgresql")]),
            _skill("postgresql", relations=[_edge("related", "postgis")]),
        )
        assert len(vocabulary) == 2

    def test_concept_with_member_is_valid(self) -> None:
        """Positive: a concept that a skill lists as broader is fine."""
        vocabulary = _vocabulary(
            _skill("databases", "concept"),
            _skill("postgresql", relations=[_edge("broader", "databases")]),
        )
        assert vocabulary.get("databases") is not None

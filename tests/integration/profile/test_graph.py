"""Integration tests for profile/graph.py — the recursive skill walk in Postgres."""

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from job_finder.profile.graph import expand_skills


class TestExpandSkills:
    """Pins which edges are walked, in which direction, and how far."""

    def test_alternative_then_related(self, seeded: Session) -> None:
        """Positive: django → fastapi (alternative) → sqlalchemy (related)."""
        assert expand_skills(seeded, ["django"]) == {
            "django": 0, "fastapi": 1, "sqlalchemy": 2
        }

    def test_concept_reaches_its_members(self, seeded: Session) -> None:
        """Positive: broader edges are walked down, from the group to members."""
        reached = expand_skills(seeded, ["relational-databases"], max_hops=2)
        assert reached == {
            "relational-databases": 0, "postgresql": 1, "postgis": 2,
            "sqlalchemy": 2,  # related to postgresql
        }

    def test_broader_is_not_walked_up(self, seeded: Session) -> None:
        """Negative: from postgis, the walk doesn't climb to its groups."""
        assert expand_skills(seeded, ["postgis"], max_hops=3) == {"postgis": 0}

    def test_fewest_hops_wins(self, seeded: Session) -> None:
        """Positive: a skill reached two ways keeps the shorter distance."""
        reached = expand_skills(seeded, ["django", "sqlalchemy"])
        assert reached["sqlalchemy"] == 0 and reached["postgresql"] == 1

    def test_retired_skills_are_left_out(self, seeded: Session) -> None:
        """Negative: a retired skill is not returned."""
        seeded.execute(text("UPDATE skill SET retired_at = now() "
                            "WHERE id = 'sqlalchemy'"))
        assert "sqlalchemy" not in expand_skills(seeded, ["django"])

    def test_edge_cases(self, seeded: Session) -> None:
        """Negative: no seeds, unknown seeds and zero hops give little or nothing."""
        assert expand_skills(seeded, []) == {}
        assert expand_skills(seeded, ["cobol"]) == {}
        assert expand_skills(seeded, ["django"], max_hops=0) == {"django": 0}
        with pytest.raises(ValueError, match="max_hops"):
            expand_skills(seeded, ["django"], max_hops=-1)

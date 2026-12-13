"""job_finder/profile/graph.py — Walk the skill relations in Postgres.

Matching uses this to reach evidence a posting didn't name (see
docs/profile_model.md §6): from the skills a requirement maps to, follow
``skill_relation`` edges for a few hops with one recursive query.

Which edges are followed:

- ``related`` and ``alternative`` in both directions (they have none);
- ``broader`` only downwards, from a group to its narrower skills, so a
  requirement for "a Python web framework" reaches ``fastapi``. Going up
  (``fastapi`` → ``python``) is a different claim and is not walked.

Retired skills are left out of the result.
"""

from collections.abc import Collection

from sqlalchemy import bindparam, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Session
from sqlalchemy.types import String

from job_finder.db.base import one_of
from job_finder.profile.model import RelationType

#: Hops followed when the caller doesn't say.
DEFAULT_MAX_HOPS = 2

#: Edges walked as stored; every edge is also walked the other way, which for
#: ``broader`` is from the group down to its narrower skill.
_FORWARD = one_of("type", [kind.value for kind in RelationType if kind.symmetric])

_EXPAND = text(
    f"""
    WITH RECURSIVE edge (src, dst) AS (
        SELECT from_skill, to_skill FROM skill_relation WHERE {_FORWARD}
        UNION ALL
        SELECT to_skill, from_skill FROM skill_relation
    ),
    walk (skill_id, hops) AS (
        SELECT seed, 0 FROM unnest(:seeds) AS seed
        UNION
        SELECT edge.dst, walk.hops + 1
        FROM walk JOIN edge ON edge.src = walk.skill_id
        WHERE walk.hops < :max_hops
    )
    SELECT walk.skill_id, min(walk.hops)
    FROM walk JOIN skill ON skill.id = walk.skill_id
    WHERE skill.retired_at IS NULL
    GROUP BY walk.skill_id
    """
).bindparams(bindparam("seeds", type_=ARRAY(String)))


def expand_skills(
    session: Session, seeds: Collection[str], max_hops: int = DEFAULT_MAX_HOPS
) -> dict[str, int]:
    """Return the skills reachable from ``seeds`` and their distance in hops.

    Args:
        session: Session on the profile database.
        seeds: Skill IDs to start from; unknown IDs are ignored.
        max_hops: Most edges to follow from a seed; 0 returns the seeds.

    Returns:
        Skill ID → fewest hops from any seed; seeds have 0.

    Raises:
        ValueError: If ``max_hops`` is negative.
    """
    if max_hops < 0:
        raise ValueError(f"max_hops must be 0 or more, got {max_hops}")
    if not seeds:
        return {}
    rows = session.execute(_EXPAND, {"seeds": list(seeds), "max_hops": max_hops})
    return dict(rows.all())

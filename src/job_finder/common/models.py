"""job_finder/common/models.py — The base of every pydantic model, and a rule helper.

Every model in the package is an immutable value that rejects unknown keys,
so a typo in a YAML file fails at load time instead of being ignored, and a
validated object can't be changed into an invalid one. Derive a changed copy
with ``model_copy(update=...)``.
"""

from collections.abc import Hashable, Iterable

from pydantic import BaseModel, ConfigDict


class FrozenModel(BaseModel):
    """A pydantic model that forbids unknown fields and is immutable."""

    model_config = ConfigDict(extra="forbid", frozen=True)


def check_unique(values: Iterable[Hashable], what: str) -> None:
    """Raise if a value repeats; for use inside model validators.

    Args:
        values: The values that must be unique.
        what: What they are, for the message (``item id``).

    Raises:
        ValueError: Naming the first repeated value.
    """
    seen: set[Hashable] = set()
    for value in values:
        if value in seen:
            raise ValueError(f"duplicate {what} {value!r}")
        seen.add(value)

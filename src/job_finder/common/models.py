"""job_finder/common/models.py — The base class of every pydantic model.

Every model in the package is an immutable value that rejects unknown keys,
so a typo in a YAML file fails at load time instead of being ignored, and a
validated object can't be changed into an invalid one. Derive a changed copy
with ``model_copy(update=...)``.
"""

from pydantic import BaseModel, ConfigDict


class FrozenModel(BaseModel):
    """A pydantic model that forbids unknown fields and is immutable."""

    model_config = ConfigDict(extra="forbid", frozen=True)

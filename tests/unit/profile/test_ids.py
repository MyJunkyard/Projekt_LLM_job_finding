"""Unit tests for profile/ids.py — ID formats and assigning new IDs."""

import pytest
from pydantic import TypeAdapter, ValidationError

from job_finder.profile.ids import IdAllocator, ItemId, KnownIds, RoleId, SkillId


class TestFormats:
    """Pins the three ID formats."""

    @pytest.mark.parametrize(
        ("id_type", "valid", "invalid"),
        [
            (RoleId, ["r01", "r123"], ["r1", "R01", "i001"]),
            (ItemId, ["i001", "i1000"], ["i01", "r001"]),
            (SkillId, ["fastapi", "ci-cd"], ["FastAPI", "ci_cd"]),
        ],
    )
    def test_formats(self, id_type: object, valid: list[str],
                     invalid: list[str]) -> None:
        """Negative: only the documented form passes."""
        adapter: TypeAdapter[str] = TypeAdapter(id_type)
        for value in valid:
            adapter.validate_python(value)
        for value in invalid:
            with pytest.raises(ValidationError):
                adapter.validate_python(value)


class TestIdAllocator:
    """Pins that new IDs follow every ID already taken."""

    def test_starts_at_one(self) -> None:
        """Positive: an empty allocator hands out r01 and i001."""
        ids = IdAllocator()
        assert (ids.new_role_id(), ids.new_item_id(), ids.new_item_id()) == (
            "r01", "i001", "i002"
        )
        assert ids.assigned == ("r01", "i001", "i002")

    def test_counts_on_from_the_highest_reserved(self) -> None:
        """Positive: gaps are not filled; skill slugs are ignored."""
        ids = IdAllocator()
        ids.reserve(["r03", "i002", "i010", "fastapi"])
        assert (ids.new_role_id(), ids.new_item_id()) == ("r04", "i011")

    def test_after_known_skips_retired_ids(self) -> None:
        """Negative: a retired number is never handed out again."""
        known = KnownIds(roles=frozenset({"r01"}), items=frozenset({"i001", "i002"}),
                         retired_items=frozenset({"i002"}))
        ids = IdAllocator.after(known)
        assert ids.new_item_id() == "i003"
        assert ids.assigned == ("i003",)

    def test_grows_past_its_digits(self) -> None:
        """Positive: after r99 comes r100."""
        ids = IdAllocator()
        ids.reserve(["r99"])
        assert ids.new_role_id() == "r100"

"""Unit tests for common/hashing.py — file, canonical-JSON and model hashes."""

from pathlib import Path

from job_finder.common.hashing import file_sha256, json_hash, model_hash
from job_finder.common.models import FrozenModel


class _Inner(FrozenModel):
    value: int
    note: str | None = None


class _Outer(FrozenModel):
    name: str
    inner: _Inner
    tags: tuple[str, ...] = ()


class _WiderOuter(_Outer):
    """_Outer with a field added later."""

    extra: str | None = None


class TestFileSha256:
    """Pins that the hash is over the exact bytes."""

    def test_known_value(self, tmp_path: Path) -> None:
        """Positive: matches the sha256 of the bytes 'abc'."""
        path = tmp_path / "f"
        path.write_bytes(b"abc")
        assert file_sha256(path) == (
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        )

    def test_line_endings_change_the_hash(self, tmp_path: Path) -> None:
        """Negative: CRLF and LF versions of a text differ (why raw/ is -text)."""
        lf, crlf = tmp_path / "lf", tmp_path / "crlf"
        lf.write_bytes(b"a\nb\n")
        crlf.write_bytes(b"a\r\nb\r\n")
        assert file_sha256(lf) != file_sha256(crlf)


class TestJsonHash:
    """Pins the canonical form: stored translation hashes depend on it."""

    def test_known_value(self) -> None:
        """Positive: sorted keys, compact separators, raw Unicode."""
        # sha256 of the bytes '{"a":"ł","b":1}'
        assert json_hash({"b": 1, "a": "ł"}) == (
            "56807343260bbf482ced2ee253896e74237e0d3fb1c2d26dc3b8cf67e75a0ea9"
        )

    def test_key_order_does_not_matter(self) -> None:
        """Positive: the same mapping in another order hashes the same."""
        assert json_hash({"a": 1, "b": [1, 2]}) == json_hash({"b": [1, 2], "a": 1})

    def test_content_matters(self) -> None:
        """Negative: a changed value or list order changes the hash."""
        assert json_hash({"a": [1, 2]}) != json_hash({"a": [2, 1]})


class TestModelHash:
    """Pins that a model's hash is its content without the defaulted fields."""

    def test_defaulted_fields_are_left_out(self) -> None:
        """Positive: fields at their default don't count, nested ones too."""
        model = _Outer(name="a", inner=_Inner(value=1))
        assert model_hash(model) == json_hash({"name": "a", "inner": {"value": 1}})

    def test_a_field_added_later_keeps_the_hash(self) -> None:
        """Positive: a subclass with a new defaulted field hashes the same."""
        assert model_hash(_WiderOuter(name="a", inner=_Inner(value=1))) == (
            model_hash(_Outer(name="a", inner=_Inner(value=1)))
        )

    def test_exclude(self) -> None:
        """Positive: excluded fields don't count, whatever their value."""
        tagged = _Outer(name="a", inner=_Inner(value=1), tags=("x",))
        assert model_hash(tagged, exclude={"tags"}) == (
            model_hash(_Outer(name="a", inner=_Inner(value=1)))
        )

    def test_content_matters(self) -> None:
        """Negative: a changed value, or a field set off its default, changes it."""
        base = model_hash(_Outer(name="a", inner=_Inner(value=1)))
        assert base != model_hash(_Outer(name="a", inner=_Inner(value=2)))
        assert base != model_hash(_Outer(name="a", inner=_Inner(value=1, note="n")))

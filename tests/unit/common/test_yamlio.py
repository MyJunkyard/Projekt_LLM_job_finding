"""Unit tests for common/yamlio.py — reading, validating and writing YAML."""

from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from job_finder.common.models import FrozenModel
from job_finder.common.yamlio import (
    LOAD_ERRORS,
    UnreadableFileError,
    dump_yaml,
    load_model,
    read_yaml,
)


class _Point(FrozenModel):
    x: int = 0
    y: int = 0


#: Polish text saved as cp1250, as some Windows editors do; not valid UTF-8.
_CP1250 = "city: Wrocław\n".encode("cp1250")


def _write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


class TestReadYaml:
    """Pins the result for valid, empty, missing and malformed files."""

    def test_reads_mapping(self, tmp_path: Path) -> None:
        """Positive: a mapping comes back as a dict."""
        path = _write(tmp_path / "f.yaml", "a: 1\nb: [x, y]\n")
        assert read_yaml(path, what="test file", hint="h") == {"a": 1, "b": ["x", "y"]}

    def test_empty_file_is_empty_mapping(self, tmp_path: Path) -> None:
        """Positive: an empty file reads as {}."""
        assert read_yaml(_write(tmp_path / "f.yaml", ""), what="w", hint="h") == {}

    def test_missing_file_names_what_and_hint(self, tmp_path: Path) -> None:
        """Negative: the message says what is missing, where, and the fix."""
        with pytest.raises(FileNotFoundError,
                           match=r"test file not found at .*absent.yaml; run x"):
            read_yaml(tmp_path / "absent.yaml", what="test file", hint="run x")

    @pytest.mark.parametrize("text", ["a: [unclosed\n", "? [a, b]\n: 1\n"])
    def test_malformed_yaml_raises(self, tmp_path: Path, text: str) -> None:
        """Negative: malformed YAML, or an unhashable key, raises yaml.YAMLError."""
        with pytest.raises(yaml.YAMLError):
            read_yaml(_write(tmp_path / "f.yaml", text), what="w", hint="h")

    @pytest.mark.parametrize(
        ("text", "key", "line"),
        [("a: 1\nb: 2\na: 3\n", "a", 3),
         ("texts:\n  pl: {text: x}\n  en: {text: y}\n  pl: {text: z}\n", "pl", 4)],
    )
    def test_repeated_key_is_named_with_its_line(
        self, tmp_path: Path, text: str, key: str, line: int
    ) -> None:
        """Negative: a key repeated in one mapping is refused, at any depth."""
        with pytest.raises(yaml.YAMLError,
                           match=rf"(?s)duplicate key '{key}'.*line {line},"):
            read_yaml(_write(tmp_path / "f.yaml", text), what="w", hint="h")

    def test_same_key_in_different_mappings_is_fine(self, tmp_path: Path) -> None:
        """Positive: keys repeat across mappings; a merged key may be overridden."""
        text = "a: {x: 1}\nb: {x: 2}\nbase: &base {y: 1}\nc:\n  <<: *base\n  y: 2\n"
        assert read_yaml(_write(tmp_path / "f.yaml", text), what="w", hint="h") == {
            "a": {"x": 1}, "b": {"x": 2}, "base": {"y": 1}, "c": {"y": 2},
        }

    def test_not_utf8_names_the_fix(self, tmp_path: Path) -> None:
        """Negative: a file in another encoding says to save it as UTF-8."""
        path = tmp_path / "f.yaml"
        path.write_bytes(_CP1250)
        with pytest.raises(
            UnreadableFileError,
            match=r"test file at .*f.yaml is not UTF-8.*save it as UTF-8",
        ):
            read_yaml(path, what="test file", hint="h")

    def test_unreadable_file(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Negative: a file that can't be read raises UnreadableFileError."""
        path = _write(tmp_path / "f.yaml", "a: 1\n")

        def refuse(*args: object, **kwargs: object) -> str:
            raise PermissionError("access denied")

        monkeypatch.setattr(Path, "read_text", refuse)
        with pytest.raises(UnreadableFileError,
                           match="cannot read test file at .*access denied"):
            read_yaml(path, what="test file", hint="h")


class TestLoadModel:
    """Pins validation into a model and the error set callers catch."""

    def test_validates_into_model(self, tmp_path: Path) -> None:
        """Positive: the content becomes the model; an empty file the defaults."""
        assert load_model(_write(tmp_path / "f.yaml", "x: 2\n"), _Point, what="w",
                          hint="h") == _Point(x=2)
        assert load_model(_write(tmp_path / "e.yaml", ""), _Point, what="w",
                          hint="h") == _Point()

    @pytest.mark.parametrize("text", ["z: 1\n", "x: nope\n", "- a list\n"])
    def test_invalid_content_raises(self, tmp_path: Path, text: str) -> None:
        """Negative: unknown keys, bad values and non-mappings fail validation."""
        with pytest.raises(ValidationError):
            load_model(_write(tmp_path / "f.yaml", text), _Point, what="w", hint="h")

    @pytest.mark.parametrize(
        "content",
        [None, b"x: [unclosed\n", b"- a list\n", b"x: nope\n", _CP1250,
         b"x: 1\nx: 2\n"],
        ids=["missing", "malformed", "not-a-mapping", "invalid", "not-utf8",
             "repeated-key"],
    )
    def test_load_errors_catch_every_failure(
        self, tmp_path: Path, content: bytes | None
    ) -> None:
        """Negative: every way a file can be unusable raises one of LOAD_ERRORS."""
        path = tmp_path / "f.yaml"
        if content is not None:
            path.write_bytes(content)
        with pytest.raises(LOAD_ERRORS):
            load_model(path, _Point, what="w", hint="h")


class TestDumpYaml:
    """Pins the written form."""

    def test_keeps_key_order_unicode_and_header(self) -> None:
        """Positive: keys stay in order, Unicode is literal, header comes first."""
        text = dump_yaml({"b": "Wrocław", "a": [1, 2]}, header="# head\n")
        assert text == "# head\nb: Wrocław\na:\n- 1\n- 2\n"

    def test_round_trips(self) -> None:
        """Positive: dumped data parses back to the same data."""
        data = {"name": "Ewa", "items": [{"id": "i001", "text": "x" * 120}]}
        assert yaml.safe_load(dump_yaml(data)) == data

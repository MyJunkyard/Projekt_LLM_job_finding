"""Unit tests for common/yamlio.py — reading, validating and writing YAML."""

from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from job_finder.common.models import FrozenModel
from job_finder.common.yamlio import LOAD_ERRORS, dump_yaml, load_model, read_yaml


class _Point(FrozenModel):
    x: int = 0
    y: int = 0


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

    def test_malformed_yaml_raises(self, tmp_path: Path) -> None:
        """Negative: malformed YAML propagates yaml.YAMLError."""
        with pytest.raises(yaml.YAMLError):
            read_yaml(_write(tmp_path / "f.yaml", "a: [unclosed\n"), what="w",
                      hint="h")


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

    def test_load_errors_cover_every_failure(self) -> None:
        """Positive: callers can catch every load failure with LOAD_ERRORS."""
        assert set(LOAD_ERRORS) == {FileNotFoundError, yaml.YAMLError,
                                    ValidationError}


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

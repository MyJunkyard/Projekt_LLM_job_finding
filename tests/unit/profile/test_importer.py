"""Unit tests for profile/importer.py — the file check before any database work."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from job_finder.profile import importer


class TestReadFile:
    """Pins that a bad file fails before a database is needed."""

    def test_valid_file(self, persona_path: Path) -> None:
        """Positive: the persona reads and keeps its path."""
        assert importer.read_file(persona_path).path == persona_path

    def test_missing_file(self, tmp_path: Path) -> None:
        """Negative: a missing file names the export command."""
        with pytest.raises(FileNotFoundError, match="profile export"):
            importer.read_file(tmp_path / "nope.yaml")

    def test_invalid_file(self, tmp_path: Path) -> None:
        """Negative: content that breaks a rule fails here."""
        path = tmp_path / "p.yaml"
        path.write_text("version: 1\n", encoding="utf-8")
        with pytest.raises(ValidationError, match="basics"):
            importer.read_file(path)

"""Unit tests for db/migrate.py — Alembic config, revision history, new revisions.

These tests only read or copy the migration scripts; they need no database.
"""

import re
import shutil
from pathlib import Path

import pytest
from alembic.script import ScriptDirectory

from job_finder.db import migrate


@pytest.fixture
def migrations_copy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A copy of the packaged migrations that tests may write into."""
    target = tmp_path / "migrations"
    shutil.copytree(migrate.MIGRATIONS_DIR, target,
                    ignore=shutil.ignore_patterns("__pycache__"))
    monkeypatch.setattr(migrate, "MIGRATIONS_DIR", target)
    return target


class TestAlembicConfig:
    """Pins that Alembic finds the packaged scripts and receives the URL."""

    def test_points_at_packaged_migrations(self) -> None:
        """Positive: script_location holds env.py and the revision template."""
        location = Path(migrate.alembic_config().get_main_option("script_location")
                        or "")
        assert (location / "env.py").is_file()
        assert (location / "script.py.mako").is_file()

    def test_url_passed_in_attributes(self) -> None:
        """Positive: the URL reaches env.py through config.attributes."""
        assert migrate.alembic_config(None).attributes["url"] is None


class TestRevisionHistory:
    """Pins invariants of the committed revision files."""

    def test_single_head(self) -> None:
        """Positive: the history is linear, with exactly one head."""
        scripts = ScriptDirectory.from_config(migrate.alembic_config())
        assert len(scripts.get_heads()) == 1
        assert migrate.head_revision() == scripts.get_heads()[0]

    def test_revision_files_are_valid_module_names(self) -> None:
        """Positive: every revision file name is a valid Python module name."""
        versions = migrate.MIGRATIONS_DIR / "versions"
        names = [p.stem for p in versions.glob("*.py") if p.stem != "__init__"]
        assert names
        assert all(name.isidentifier() for name in names)


class TestCreateRevision:
    """Pins how new revision files are written."""

    def test_empty_revision_chains_to_head(self, migrations_copy: Path) -> None:
        """Positive: an empty revision is named by date and follows the head."""
        head = migrate.head_revision()
        paths = migrate.create_revision(None, "add postings", autogenerate=False)
        assert len(paths) == 1
        assert re.fullmatch(r"m\d{8}_[0-9a-f]+_add_postings\.py", paths[0].name)
        assert paths[0].parent == migrations_copy / "versions"
        text = paths[0].read_text(encoding="utf-8")
        assert f"down_revision: str | Sequence[str] | None = {head!r}" in text
        assert " \n" not in text

    def test_autogenerate_without_url_raises(self) -> None:
        """Negative: autogenerate needs a database to compare against."""
        with pytest.raises(ValueError, match="needs a database URL"):
            migrate.create_revision(None, "x", autogenerate=True)

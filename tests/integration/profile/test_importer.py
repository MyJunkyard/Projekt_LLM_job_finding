"""Integration tests for profile/importer.py — planning, applying and exporting."""

from pathlib import Path
from typing import Any

import pytest
import yaml
from sqlalchemy.orm import Session

from job_finder.profile import importer, repository
from job_finder.profile.changes import Action, ImportPlan, ProfileImportError
from job_finder.profile.model import MasterProfile
from job_finder.profile.yaml_file import dump_profile


def _write(tmp_path: Path, data: dict[str, Any], name: str = "p.yaml") -> Path:
    path = tmp_path / name
    path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
                    encoding="utf-8")
    return path


def _file_data(persona_path: Path) -> dict[str, Any]:
    data = yaml.safe_load(persona_path.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def _import(session: Session, path: Path) -> ImportPlan:
    plan = importer.plan_file_import(session, importer.read_file(path))
    importer.apply_import(session, plan)
    return plan


class TestImport:
    """Pins the plan against the database and its numbering."""

    def test_first_import(
        self, db_session: Session, persona_path: Path, persona: MasterProfile
    ) -> None:
        """Positive: everything is added, then read back as planned."""
        plan = _import(db_session, persona_path)
        assert {change.action for change in plan.changes} == {Action.ADD}
        assert plan.new_ids == ()
        assert repository.read_profile(db_session) == persona.with_source_hashes()

    def test_new_entries_numbered_after_retired_ids(
        self, db_session: Session, persona_path: Path, tmp_path: Path
    ) -> None:
        """Negative: a new item skips the number of a retired one."""
        data = _file_data(persona_path)
        _import(db_session, persona_path)
        data["items"].pop()  # retires i015
        _import(db_session, _write(tmp_path, data))
        data["items"].append({"kind": "award", "start": 2026,
                              "texts": {"en": {"title": "Prize"}}})
        plan = _import(db_session, _write(tmp_path, data, "new.yaml"))
        assert plan.new_ids == ("i016",)
        assert plan.profile.items[-1].id == "i016"

    def test_retired_id_is_refused(
        self, db_session: Session, persona_path: Path, tmp_path: Path
    ) -> None:
        """Negative: a file that brings back a retired ID is refused."""
        data = _file_data(persona_path)
        _import(db_session, persona_path)
        data["items"].pop()
        _import(db_session, _write(tmp_path, data))
        with pytest.raises(ProfileImportError, match="item i015 is retired"):
            importer.plan_file_import(db_session, importer.read_file(persona_path))


class TestExport:
    """Pins the exported file."""

    def test_export_writes_the_stored_profile(
        self, seeded: Session, tmp_path: Path
    ) -> None:
        """Positive: the file is the stored profile; a differing old file is kept."""
        path = tmp_path / "out.yaml"
        path.write_text("# old\n", encoding="utf-8")
        backup = importer.export_file(seeded, path)
        assert backup is not None and backup.parent == tmp_path
        assert backup.name.startswith("out.yaml.") and backup.suffix == ".bak"
        assert path.read_text(encoding="utf-8") == dump_profile(
            repository.read_profile(seeded)
        )

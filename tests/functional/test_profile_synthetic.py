"""Functional tests for the profile commands — the synthetic persona through the CLI.

Each test drives ``python -m job_finder profile …`` against its own migrated
database, with real commits, so the checks deferred to commit time run too.
"""

import logging
from pathlib import Path
from typing import Any

import pytest
import yaml
from sqlalchemy import URL, insert
from sqlalchemy.orm import Session

from job_finder.cli import main
from job_finder.profile import importer, tables
from job_finder.profile.model import MasterProfile
from job_finder.profile.yaml_file import load_profile
from tests.fixtures.db import write_db_config


@pytest.fixture
def config(migrated_db_url: URL, tmp_path: Path) -> str:
    """Path of a config for this test's migrated database."""
    return str(write_db_config(migrated_db_url, tmp_path))


class TestPersonaRoundTrip:
    """Pins that the persona imports into a fresh database and round-trips."""

    def test_import_export_reimport(
        self,
        config: str,
        persona_path: Path,
        persona: MasterProfile,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Positive: import, export, and a second import that changes nothing."""
        exported = tmp_path / "profile.yaml"
        assert main(["--config", config, "profile", "import", str(persona_path),
                     "--yes"]) == 0
        assert main(["--config", config, "profile", "export", str(exported)]) == 0
        assert load_profile(exported) == persona.with_source_hashes()
        with caplog.at_level(logging.INFO, logger="job_finder.cli"):
            assert main(["--config", config, "profile", "import", str(exported),
                         "--dry-run"]) == 0
        assert "The database already matches" in caplog.text

    def test_edit_retire_and_new_ids(
        self, config: str, persona_path: Path, tmp_path: Path
    ) -> None:
        """Positive: a removed item is retired; a new one gets an ID on export."""
        profile = tmp_path / "profile.yaml"
        main(["--config", config, "profile", "import", str(persona_path), "--yes"])
        main(["--config", config, "profile", "export", str(profile)])
        data = yaml.safe_load(profile.read_text(encoding="utf-8"))
        role = data["roles"][2]
        role["items"] = [item for item in role["items"] if item["id"] != "i011"]
        role["items"].append({"kind": "achievement",
                              "texts": {"en": {"text": "Cut cloud costs by 20%."}}})
        data["skills"] = [s for s in data["skills"] if s["id"] != "mentoring"]
        profile.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")

        assert main(["--config", config, "profile", "import", str(profile),
                     "--yes"]) == 0
        assert main(["--config", config, "profile", "export", str(profile)]) == 0
        ids = [item.id for _, item in load_profile(profile).all_items()]
        assert "i011" not in ids and ids.count("i016") == 1
        assert len(list(tmp_path.glob("profile.yaml.*.bak"))) == 1


class TestImportSafety:
    """Pins the confirmation and the database's last word."""

    def test_answer_no_writes_nothing(
        self,
        config: str,
        persona_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Negative: in a terminal, anything but yes leaves the database empty."""
        monkeypatch.setattr("sys.stdin.isatty", lambda: True)
        monkeypatch.setattr("builtins.input", lambda prompt: "n")
        with caplog.at_level(logging.INFO, logger="job_finder.cli"):
            assert main(["--config", config, "profile", "import",
                         str(persona_path)]) == 0
        assert "Nothing written" in caplog.text
        assert main(["--config", config, "profile", "export", "out.yaml"]) == 1

    def test_dry_run_writes_nothing(
        self, config: str, persona_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Negative: --dry-run lists the changes and leaves the database empty."""
        with caplog.at_level(logging.INFO, logger="job_finder.cli"):
            assert main(["--config", config, "profile", "import",
                         str(persona_path), "--dry-run"]) == 0
        assert "add item i007" in caplog.text
        assert "item i007: de text was translated" in caplog.text
        assert "Dry run: nothing written" in caplog.text
        assert main(["--config", config, "profile", "export", "out.yaml"]) == 1

    def test_answer_yes_writes(
        self, config: str, persona_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Positive: answering yes in a terminal writes the profile."""
        monkeypatch.setattr("sys.stdin.isatty", lambda: True)
        monkeypatch.setattr("builtins.input", lambda prompt: "y")
        assert main(["--config", config, "profile", "import",
                     str(persona_path)]) == 0
        assert main(["--config", config, "profile", "export", "out.yaml"]) == 0

    def test_database_rejection_rolls_back(
        self,
        config: str,
        persona_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Negative: a write the database refuses at commit leaves nothing behind."""
        real_apply = importer.apply_import

        def apply_with_empty_concept(session: Session, plan: Any) -> None:
            real_apply(session, plan)
            session.execute(insert(tables.Skill).values(
                id="message-queues", position=99, name="Message queues",
                kind="concept"))

        monkeypatch.setattr(importer, "apply_import", apply_with_empty_concept)
        with caplog.at_level(logging.ERROR, logger="job_finder.cli"):
            assert main(["--config", config, "profile", "import",
                         str(persona_path), "--yes"]) == 1
        assert "has no narrower skill" in caplog.text
        assert main(["--config", config, "profile", "export", "out.yaml"]) == 1

    def test_database_rejection_while_writing_rolls_back(
        self,
        config: str,
        persona_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Negative: a row the database refuses as it is written leaves nothing."""
        real_apply = importer.apply_import

        def apply_with_bad_id(session: Session, plan: Any) -> None:
            real_apply(session, plan)
            session.execute(insert(tables.Skill).values(
                id="Not A Slug", position=99, name="Bad", kind="tool"))

        monkeypatch.setattr(importer, "apply_import", apply_with_bad_id)
        with caplog.at_level(logging.ERROR, logger="job_finder.cli"):
            assert main(["--config", config, "profile", "import",
                         str(persona_path), "--yes"]) == 1
        assert "The database rejected the import" in caplog.text
        assert "id_format" in caplog.text
        assert main(["--config", config, "profile", "export", "out.yaml"]) == 1

    def test_retired_id_is_refused(
        self, config: str, persona_path: Path, tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Negative: a file that reuses a retired ID is refused with exit 1."""
        main(["--config", config, "profile", "import", str(persona_path), "--yes"])
        data = yaml.safe_load(persona_path.read_text(encoding="utf-8"))
        data["items"].pop()  # retires i015
        reduced = tmp_path / "reduced.yaml"
        reduced.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
        main(["--config", config, "profile", "import", str(reduced), "--yes"])
        with caplog.at_level(logging.ERROR, logger="job_finder.cli"):
            assert main(["--config", config, "profile", "import",
                         str(persona_path), "--yes"]) == 1
        assert "item i015 is retired" in caplog.text

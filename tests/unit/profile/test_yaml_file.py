"""Unit tests for profile/yaml_file.py — the file format, shorthands and new IDs."""

import os
import re
from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from job_finder.profile import yaml_file
from job_finder.profile.ids import IdAllocator, KnownIds
from job_finder.profile.model import MasterProfile, Origin, PartialDate, RelationType
from job_finder.profile.yaml_file import (
    FORMAT_VERSION,
    HEADER,
    dump_profile,
    load_profile,
    parse_profile,
    write_profile,
)


def _file_data(persona_path: Path) -> dict[str, Any]:
    data = yaml.safe_load(persona_path.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def _skill(data: dict[str, Any], skill_id: str) -> dict[str, Any]:
    return next(skill for skill in data["skills"] if skill["id"] == skill_id)


def _new_role() -> dict[str, Any]:
    return {
        "kind": "work", "organisation": "Nowa Firma", "start": "2026-01",
        "texts": {"en": {"title": "Engineer"}},
        "items": [{"kind": "achievement", "texts": {"en": {"text": "New."}}}],
    }


class TestReading:
    """Pins how the file's forms become the model."""

    def test_flat_dates_become_a_period(self, persona: MasterProfile) -> None:
        """Positive: start and end on a role or item form its period."""
        role = persona.roles[0]
        assert (role.period.start, role.period.end) == (
            PartialDate(2017, 10), PartialDate(2019, 7)
        )
        assert persona.item("i003").period is None

    def test_shorthands_expand(self, persona: MasterProfile) -> None:
        """Positive: plain strings are user labels, bare refs and authored edges."""
        postgresql = persona.skill("postgresql")
        assert postgresql.labels["en"][0].source is Origin.USER
        assert postgresql.refs["wikidata"].ref == "Q192490"
        assert postgresql.refs["wikidata"].label is None
        fastapi = persona.skill("fastapi")
        assert [(e.type, e.skill, e.source) for e in fastapi.relations] == [
            (RelationType.BROADER, "python-web-frameworks", Origin.USER),
            (RelationType.RELATED, "sqlalchemy", Origin.STACKOVERFLOW),
        ]

    @pytest.mark.parametrize(
        ("change", "message"),
        [
            (lambda d: d.pop("version"), "version"),
            (lambda d: d.update(version=2), "version"),
            (lambda d: d["items"][0].pop("start"), "standalone item i013"),
            (lambda d: d["roles"][0].pop("start"), "period"),
            (lambda d: d["items"][1].pop("start"), "period.start"),
            (lambda d: _skill(d, "docker").update(related=["docker"]), "itself"),
            (lambda d: _skill(d, "docker").update(broader="linux"), "relations"),
            (lambda d: d["roles"][0].update(colour="red"), "colour"),
            (lambda d: d["roles"][0].update(period={"start": "2017-10"}),
             r"roles\.0\.start\s+Extra inputs"),
            (lambda d: _skill(d, "fastapi").update(relations="sqlalchemy"),
             "relations"),
        ],
    )
    def test_invalid_files(
        self, persona_path: Path, change: Any, message: str
    ) -> None:
        """Negative: a wrong version, missing dates, bad edges, unknown keys fail."""
        data = _file_data(persona_path)
        change(data)
        with pytest.raises(ValidationError, match=message):
            parse_profile(data)

    def test_long_and_short_relations_merge(
        self, persona_path: Path, persona: MasterProfile
    ) -> None:
        """Positive: `relations` next to `broader` in one skill: both are kept."""
        data = _file_data(persona_path)
        fastapi = _skill(data, "fastapi")
        fastapi["relations"] = [{"type": "related"} | edge
                                for edge in fastapi.pop("related")]
        assert parse_profile(data) == persona

    def test_not_a_mapping(self) -> None:
        """Negative: a list or a scalar is not a profile, nor are scalar roles."""
        with pytest.raises(ValidationError):
            parse_profile(["a"])
        with pytest.raises(ValidationError, match="roles"):
            parse_profile({"version": 1, "basics": {"full_name": "Ewa"},
                           "roles": "r01"})

    def test_minimal_profile(self) -> None:
        """Positive: a name is a whole profile; it dumps back to just that."""
        profile = parse_profile({"version": 1, "basics": {"full_name": "Ewa"}})
        assert dump_profile(profile) == (
            HEADER + "version: 1\nbasics:\n  full_name: Ewa\n"
        )

    def test_missing_file_names_the_fix(self, tmp_path: Path) -> None:
        """Negative: a missing file points at profile export."""
        with pytest.raises(FileNotFoundError, match="profile export"):
            load_profile(tmp_path / "nope.yaml")


class TestNewIds:
    """Pins that entries without an ID get the next free one, in file order."""

    def test_numbers_after_the_files_own_ids(self, persona_path: Path) -> None:
        """Positive: without a database, numbering follows the file's highest ID."""
        data = _file_data(persona_path)
        data["roles"].append(_new_role())
        data["items"].append({"kind": "award", "start": 2026,
                              "texts": {"en": {"title": "Prize"}}})
        ids = IdAllocator()
        profile = parse_profile(data, ids)
        assert profile.roles[-1].id == "r04"
        assert [profile.roles[-1].items[0].id, profile.items[-1].id] == [
            "i016", "i017"
        ]
        assert ids.assigned == ("i016", "r04", "i017")

    def test_numbers_after_the_databases_ids(self, persona_path: Path) -> None:
        """Negative: an ID the database used (e.g. retired) is not handed out."""
        data = _file_data(persona_path)
        data["roles"].append(_new_role())
        known = KnownIds(roles=frozenset({"r07"}), items=frozenset({"i020"}))
        profile = parse_profile(data, IdAllocator.after(known))
        assert (profile.roles[-1].id, profile.roles[-1].items[0].id) == ("r08", "i021")


class TestWriting:
    """Pins the written form and the backup."""

    def test_dump_then_load_is_equal_and_stable(
        self, persona: MasterProfile, tmp_path: Path
    ) -> None:
        """Positive: the written file loads back equal and writes the same text."""
        path = tmp_path / "profile.yaml"
        path.write_text(dump_profile(persona), encoding="utf-8")
        reloaded = load_profile(path)
        assert reloaded == persona
        assert dump_profile(reloaded) == path.read_text(encoding="utf-8")

    def test_dump_is_short_and_readable(self, persona: MasterProfile) -> None:
        """Positive: header, version, flat dates, shorthands, content before review."""
        text = dump_profile(persona)
        assert text.startswith(HEADER + f"version: {FORMAT_VERSION}\n")
        data = yaml.safe_load(text)
        role = data["roles"][0]
        assert (role["start"], role["end"]) == ("2017-10", "2019-07")
        assert "period" not in role
        assert "status" not in role["texts"]["en"]
        assert list(role["texts"]["pl"]) == ["title", "summary", "status"]
        assert _skill(data, "postgresql")["labels"] == {"en": ["Postgres"]}
        assert _skill(data, "postgresql")["refs"]["wikidata"] == "Q192490"
        assert _skill(data, "fastapi")["related"] == [
            {"skill": "sqlalchemy", "source": "stackoverflow"}
        ]
        assert "relations" not in _skill(data, "fastapi")
        assert _skill(data, "data-quality")["refs"]["wikidata"] == {
            "ref": "Q1757694", "label": "data quality"
        }

    def test_write_keeps_a_differing_old_file(
        self, persona: MasterProfile, tmp_path: Path
    ) -> None:
        """Positive: same content needs no backup; other content is kept as .bak."""
        path = tmp_path / "sub" / "profile.yaml"
        assert write_profile(path, persona) is None
        assert write_profile(path, persona) is None
        path.write_text("# my unsaved edits\n", encoding="utf-8")
        backup = write_profile(path, persona)
        assert backup is not None and backup.parent == path.parent
        assert re.fullmatch(r"profile\.yaml\.\d{8}-\d{6}\.bak", backup.name)
        assert backup.read_text(encoding="utf-8") == "# my unsaved edits\n"
        assert path.read_text(encoding="utf-8") == dump_profile(persona)
        assert sorted(p.name for p in path.parent.iterdir()) == [
            "profile.yaml", backup.name
        ]

    def test_backups_never_replace_each_other(
        self, persona: MasterProfile, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Positive: two exports over edits in the same second keep both edits."""
        monkeypatch.setattr(yaml_file, "_timestamp", lambda: "20261215-120000")
        path = tmp_path / "profile.yaml"
        backups = []
        for edit in ("# first edits\n", "# second edits\n"):
            path.write_text(edit, encoding="utf-8")
            backups.append(write_profile(path, persona))
        assert [(b.name, b.read_text(encoding="utf-8")) for b in backups if b] == [
            ("profile.yaml.20261215-120000.bak", "# first edits\n"),
            ("profile.yaml.20261215-120000-2.bak", "# second edits\n"),
        ]

    def test_failed_write_keeps_the_old_file(
        self, persona: MasterProfile, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Negative: if the new file can't be put in place, the old one stays whole."""
        path = tmp_path / "profile.yaml"
        path.write_text("# old\n", encoding="utf-8")

        def fail(source: str, target: Path) -> None:
            raise OSError("disk full")

        monkeypatch.setattr(os, "replace", fail)
        with pytest.raises(OSError, match="disk full"):
            write_profile(path, persona)
        assert path.read_text(encoding="utf-8") == "# old\n"
        assert not list(tmp_path.glob("*.tmp"))

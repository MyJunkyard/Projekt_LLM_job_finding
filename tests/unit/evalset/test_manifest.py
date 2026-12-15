"""Unit tests for evalset/manifest.py — the format rules, loader and version."""

import shutil
from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from job_finder.evalset.manifest import (
    EvalsetKind,
    Manifest,
    PostingEntry,
    Targets,
    load_manifest,
)
from tests.conftest import EvalsetWriter

_SHA = "0" * 64


def _entry(posting_id: str = "pl-001", **fields: Any) -> dict[str, Any]:
    return {
        "id": posting_id,
        "language": posting_id[:2],
        "source": "synthetic",
        "captured_at": "2026-12-09",
        "raw_file": f"raw/{posting_id}.txt",
        "sha256": _SHA,
        "split": "dev",
    } | fields


def _manifest(*postings: dict[str, Any], **fields: Any) -> dict[str, Any]:
    return {
        "version": 1,
        "name": "test",
        "synthetic": True,
        "targets": {"per_language": 1, "heldout_per_language": 0},
        "postings": list(postings),
    } | fields


class TestEvalsetKind:
    """Pins the rule carried by the kind."""

    def test_only_the_synthetic_set_is_synthetic(self) -> None:
        """Positive: is_synthetic is true for exactly one kind."""
        assert [k for k in EvalsetKind if k.is_synthetic] == [EvalsetKind.SYNTHETIC]


class TestPostingEntry:
    """Pins the per-posting rules: id, raw file path, tags, variant."""

    def test_valid_entry(self) -> None:
        """Positive: a complete entry validates and keeps its values."""
        entry = PostingEntry.model_validate(
            _entry("de-012", raw_file="raw/de-012.html", tags=["mode-hybrid"],
                   split="heldout", variant_of="en-003")
        )
        assert (entry.language, entry.split, entry.tags) == (
            "de", "heldout", ("mode-hybrid",)
        )

    @pytest.mark.parametrize(
        ("fields", "match"),
        [
            ({"id": "pl-1"}, "id"),
            ({"id": "fr-001", "language": "fr"}, "language"),
            ({"language": "en"}, "must start with its language"),
            ({"raw_file": "pl-001.txt"}, "raw_file"),
            ({"raw_file": "raw/pl-002.txt"}, "raw_file"),
            ({"raw_file": "raw/pl-001.pdf"}, "raw_file"),
            ({"raw_file": "raw/../../pl-001.txt"}, "raw_file"),
            ({"sha256": "ABC"}, "sha256"),
            ({"split": "train"}, "split"),
            ({"tags": ["Mode Hybrid"]}, "tags"),
            ({"tags": ["a", "a"]}, "duplicate tag 'a'"),
            ({"source": ""}, "source"),
            ({"variant_of": "pl-001"}, "points at itself"),
            ({"salary": 1}, "salary"),
        ],
    )
    def test_invalid_entry_raises(self, fields: dict[str, Any], match: str) -> None:
        """Negative: each broken rule is rejected with a message naming it."""
        with pytest.raises(ValidationError, match=match):
            PostingEntry.model_validate(_entry() | fields)


class TestTargets:
    """Pins that the held-out target fits in the per-language target."""

    def test_heldout_within_total(self) -> None:
        """Positive: 3 of 10 held out is valid."""
        assert Targets(per_language=10, heldout_per_language=3).per_language == 10

    def test_heldout_above_total_raises(self) -> None:
        """Negative: more held-out than total postings is rejected."""
        with pytest.raises(ValidationError, match="cannot exceed"):
            Targets(per_language=2, heldout_per_language=3)


class TestManifest:
    """Pins the cross-posting rules: unique ids, variants, synthetic vs real."""

    def test_valid_manifest_with_variant_pair(self) -> None:
        """Positive: a pair in the same split and different languages is valid."""
        manifest = Manifest.model_validate(
            _manifest(_entry("pl-001"), _entry("en-001", variant_of="pl-001"))
        )
        assert [p.id for p in manifest.postings] == ["pl-001", "en-001"]
        assert manifest.complete is False

    def test_valid_real_manifest(self) -> None:
        """Positive: real postings have a url and a non-synthetic source."""
        posting = _entry(source="pracuj.pl", url="https://example.com/1")
        assert Manifest.model_validate(_manifest(posting, synthetic=False)).postings

    @pytest.mark.parametrize(
        ("postings", "fields", "match"),
        [
            ([_entry(), _entry()], {}, "duplicate posting id 'pl-001'"),
            ([_entry(variant_of="en-001")], {}, "en-001 not found"),
            ([_entry(), _entry("pl-002", variant_of="pl-001")], {}, "same language"),
            (
                [_entry(), _entry("en-001", variant_of="pl-001", split="heldout")],
                {},
                "same split",
            ),
            ([_entry(source="pracuj.pl")], {}, "synthetic set have source"),
            ([_entry(url="https://example.com")], {}, "and no url"),
            ([_entry(url="https://example.com")], {"synthetic": False}, "need a url"),
            ([_entry(source="board")], {"synthetic": False}, "need a url"),
            ([], {"version": 2}, "version"),
            ([], {"name": ""}, "name"),
        ],
    )
    def test_invalid_manifest_raises(
        self, postings: list[dict[str, Any]], fields: dict[str, Any], match: str
    ) -> None:
        """Negative: each broken cross-posting rule is rejected with its reason."""
        with pytest.raises(ValidationError, match=match):
            Manifest.model_validate(_manifest(*postings, **fields))


class TestLoadManifest:
    """Pins reading manifest.yaml from a set directory."""

    def test_loads_written_set(self, write_evalset: EvalsetWriter) -> None:
        """Positive: a written set loads with all its postings."""
        manifest = load_manifest(write_evalset())
        assert [p.id for p in manifest.postings] == ["pl-001", "en-001", "de-001"]

    def test_real_set_template_is_valid(self, repo_root: Path, tmp_path: Path) -> None:
        """Positive: the committed real-set template loads as an empty real set."""
        shutil.copyfile(repo_root / "evalsets" / "manifest.example.yaml",
                        tmp_path / "manifest.yaml")
        manifest = load_manifest(tmp_path)
        assert (manifest.synthetic, manifest.complete, manifest.postings) == (
            False, False, ()
        )
        assert manifest.targets == Targets(per_language=10, heldout_per_language=3)

    def test_missing_manifest_names_the_fix(self, tmp_path: Path) -> None:
        """Negative: a missing manifest says how to create one."""
        with pytest.raises(FileNotFoundError, match="make init"):
            load_manifest(tmp_path)

    @pytest.mark.parametrize(
        ("text", "error"),
        [("postings: [unclosed\n", yaml.YAMLError), ("- a list\n", ValidationError)],
    )
    def test_bad_file_raises(
        self, tmp_path: Path, text: str, error: type[Exception]
    ) -> None:
        """Negative: invalid YAML or a non-mapping document raises."""
        (tmp_path / "manifest.yaml").write_text(text, encoding="utf-8")
        with pytest.raises(error):
            load_manifest(tmp_path)


class TestContentHash:
    """Pins what the eval-set version depends on."""

    def test_ignores_yaml_formatting(self, write_evalset: EvalsetWriter) -> None:
        """Positive: comments and layout don't change the version."""
        directory = write_evalset()
        before = load_manifest(directory).content_hash()
        path = directory / "manifest.yaml"
        path.write_text("# a comment\n\n" + path.read_text(encoding="utf-8"),
                        encoding="utf-8")
        assert load_manifest(directory).content_hash() == before

    def test_changes_with_content(self, write_evalset: EvalsetWriter) -> None:
        """Negative: a different split gives a different version."""
        dev = load_manifest(write_evalset(["pl-001"])).content_hash()
        heldout = load_manifest(
            write_evalset([{"id": "pl-001", "split": "heldout"}])
        ).content_hash()
        assert dev != heldout

    def test_defaulted_fields_do_not_count(self) -> None:
        """Positive: a field written out at its default keeps the version."""
        implicit = Manifest.model_validate(_manifest(_entry()))
        explicit = Manifest.model_validate(
            _manifest(_entry(tags=[], variant_of=None), complete=False)
        )
        assert implicit.content_hash() == explicit.content_hash()

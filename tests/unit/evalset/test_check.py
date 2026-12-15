"""Unit tests for evalset/check.py — file checks, targets and the report."""

import pytest

from job_finder.common.hashing import file_sha256
from job_finder.evalset.check import check_evalset
from job_finder.evalset.manifest import CHECKLIST_TAGS, EvalsetKind
from tests.conftest import EvalsetWriter

_COMPLETE = {
    "complete": True,
    "targets": {"per_language": 2, "heldout_per_language": 1},
}


class TestCheckEvalset:
    """Pins the file and target checks, and that all problems are collected."""

    def test_valid_set_passes(self, write_evalset: EvalsetWriter) -> None:
        """Positive: a consistent set has no problems and counts its postings."""
        report = check_evalset(write_evalset(), EvalsetKind.SYNTHETIC)
        assert report.ok
        assert report.counts() == {("pl", "dev"): 1, ("en", "dev"): 1, ("de", "dev"): 1}

    def test_complete_set_meeting_targets_passes(
        self, write_evalset: EvalsetWriter
    ) -> None:
        """Positive: 2 per language with 1 held-out meets targets 2/1."""
        postings = [
            {"id": f"{lang}-00{n}", "split": "heldout" if n == 1 else "dev"}
            for lang in ("pl", "en", "de")
            for n in (1, 2)
        ]
        assert check_evalset(write_evalset(postings, **_COMPLETE),
                             EvalsetKind.SYNTHETIC).ok

    def test_dotfiles_in_raw_are_ignored(self, write_evalset: EvalsetWriter) -> None:
        """Positive: .gitkeep and similar files are not unlisted postings."""
        directory = write_evalset()
        (directory / "raw" / ".gitkeep").write_text("", encoding="utf-8")
        assert check_evalset(directory, EvalsetKind.SYNTHETIC).ok

    def test_empty_set_without_raw_dir_passes(
        self, write_evalset: EvalsetWriter
    ) -> None:
        """Positive: an empty, incomplete set needs no raw/ directory."""
        directory = write_evalset([])
        (directory / "raw").rmdir()
        assert check_evalset(directory, EvalsetKind.SYNTHETIC).ok

    def test_file_problems_are_all_reported(
        self, write_evalset: EvalsetWriter
    ) -> None:
        """Negative: missing, changed and unlisted files each give a problem."""
        directory = write_evalset()
        (directory / "raw" / "pl-001.txt").unlink()
        (directory / "raw" / "en-001.txt").write_bytes(b"edited\n")
        (directory / "raw" / "de-099.txt").write_bytes(b"stray\n")
        problems = check_evalset(directory, EvalsetKind.SYNTHETIC).problems
        assert len(problems) == 3
        assert "pl-001: raw file raw/pl-001.txt not found" in problems
        assert any(
            p.startswith("en-001: sha256") and file_sha256(
                directory / "raw" / "en-001.txt") in p
            for p in problems
        )
        assert "raw/de-099.txt is not listed in the manifest" in problems

    @pytest.mark.parametrize(
        ("synthetic", "kind"),
        [(True, EvalsetKind.REAL), (False, EvalsetKind.SYNTHETIC)],
    )
    def test_synthetic_flag_mismatch(
        self, write_evalset: EvalsetWriter, synthetic: bool, kind: EvalsetKind
    ) -> None:
        """Negative: a set configured as the other kind is rejected."""
        directory = write_evalset(synthetic=synthetic)
        problems = check_evalset(directory, kind).problems
        assert problems == (
            f"manifest says synthetic: {str(synthetic).lower()}, but it is "
            f"configured as the {kind} set",
        )

    def test_complete_set_below_targets(self, write_evalset: EvalsetWriter) -> None:
        """Negative: a complete set short of postings or held-out ones fails."""
        postings = ["pl-001", "pl-002", "en-001", {"id": "de-001", "split": "heldout"}]
        problems = check_evalset(write_evalset(postings, **_COMPLETE),
                                 EvalsetKind.SYNTHETIC).problems
        assert problems == (
            "en: 1 postings, a complete set needs 2",
            "en: 0 held-out postings, a complete set needs 1",
            "pl: 0 held-out postings, a complete set needs 1",
            "de: 1 postings, a complete set needs 2",
        )

    def test_incomplete_set_ignores_targets(self, write_evalset: EvalsetWriter) -> None:
        """Positive: while collecting, targets are progress, not problems."""
        directory = write_evalset(["pl-001"], targets={"per_language": 10,
                                                       "heldout_per_language": 3})
        assert check_evalset(directory, EvalsetKind.SYNTHETIC).ok


class TestReport:
    """Pins the checklist coverage."""

    def test_missing_checklist_tags(self, write_evalset: EvalsetWriter) -> None:
        """Positive: covered tags are left out, in checklist order."""
        directory = write_evalset([{"id": "pl-001", "tags": ["mode-onsite", "x"]}])
        missing = check_evalset(directory, EvalsetKind.SYNTHETIC)\
            .missing_checklist_tags()
        assert missing == CHECKLIST_TAGS[1:]


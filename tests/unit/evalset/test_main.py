"""Unit tests for evalset/main.py — file checks, targets, content hash, report."""

import logging
from pathlib import Path

import pytest

from job_finder.evalset.main import (
    check_evalset,
    content_hash,
    file_sha256,
    log_report,
)
from job_finder.evalset.manifest import CHECKLIST_TAGS, load_manifest
from tests.conftest import EvalsetWriter

_COMPLETE = {
    "complete": True,
    "targets": {"per_language": 2, "heldout_per_language": 1},
}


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


class TestContentHash:
    """Pins what the eval-set version depends on."""

    def test_ignores_yaml_formatting(
        self, write_evalset: EvalsetWriter, tmp_path: Path
    ) -> None:
        """Positive: comments and layout don't change the version."""
        directory = write_evalset()
        before = content_hash(load_manifest(directory))
        path = directory / "manifest.yaml"
        path.write_text("# a comment\n\n" + path.read_text(encoding="utf-8"),
                        encoding="utf-8")
        assert content_hash(load_manifest(directory)) == before

    def test_changes_with_content(self, write_evalset: EvalsetWriter) -> None:
        """Negative: a different split gives a different version."""
        dev = content_hash(load_manifest(write_evalset(["pl-001"])))
        heldout = content_hash(
            load_manifest(write_evalset([{"id": "pl-001", "split": "heldout"}]))
        )
        assert dev != heldout


class TestCheckEvalset:
    """Pins the file and target checks, and that all problems are collected."""

    def test_valid_set_passes(self, write_evalset: EvalsetWriter) -> None:
        """Positive: a consistent set has no problems and counts its postings."""
        report = check_evalset(write_evalset(), expect_synthetic=True)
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
                             expect_synthetic=True).ok

    def test_dotfiles_in_raw_are_ignored(self, write_evalset: EvalsetWriter) -> None:
        """Positive: .gitkeep and similar files are not unlisted postings."""
        directory = write_evalset()
        (directory / "raw" / ".gitkeep").write_text("", encoding="utf-8")
        assert check_evalset(directory, expect_synthetic=True).ok

    def test_empty_set_without_raw_dir_passes(
        self, write_evalset: EvalsetWriter
    ) -> None:
        """Positive: an empty, incomplete set needs no raw/ directory."""
        directory = write_evalset([])
        (directory / "raw").rmdir()
        assert check_evalset(directory, expect_synthetic=True).ok

    def test_file_problems_are_all_reported(
        self, write_evalset: EvalsetWriter
    ) -> None:
        """Negative: missing, changed and unlisted files each give a problem."""
        directory = write_evalset()
        (directory / "raw" / "pl-001.txt").unlink()
        (directory / "raw" / "en-001.txt").write_bytes(b"edited\n")
        (directory / "raw" / "de-099.txt").write_bytes(b"stray\n")
        problems = check_evalset(directory, expect_synthetic=True).problems
        assert len(problems) == 3
        assert "pl-001: raw file raw/pl-001.txt not found" in problems
        assert any(
            p.startswith("en-001: sha256") and file_sha256(
                directory / "raw" / "en-001.txt") in p
            for p in problems
        )
        assert "raw/de-099.txt is not listed in the manifest" in problems

    @pytest.mark.parametrize(
        ("synthetic", "expect_synthetic", "configured_as"),
        [(True, False, "real"), (False, True, "synthetic")],
    )
    def test_synthetic_flag_mismatch(
        self,
        write_evalset: EvalsetWriter,
        synthetic: bool,
        expect_synthetic: bool,
        configured_as: str,
    ) -> None:
        """Negative: a set configured as the other kind is rejected."""
        directory = write_evalset(synthetic=synthetic)
        problems = check_evalset(directory, expect_synthetic=expect_synthetic).problems
        assert problems == (
            f"manifest says synthetic: {str(synthetic).lower()}, but it is "
            f"configured as the {configured_as} set",
        )

    def test_complete_set_below_targets(self, write_evalset: EvalsetWriter) -> None:
        """Negative: a complete set short of postings or held-out ones fails."""
        postings = ["pl-001", "pl-002", "en-001", {"id": "de-001", "split": "heldout"}]
        problems = check_evalset(write_evalset(postings, **_COMPLETE),
                                 expect_synthetic=True).problems
        assert problems == (
            "pl: 0 held-out postings, a complete set needs 1",
            "en: 1 postings, a complete set needs 2",
            "en: 0 held-out postings, a complete set needs 1",
            "de: 1 postings, a complete set needs 2",
        )

    def test_incomplete_set_ignores_targets(self, write_evalset: EvalsetWriter) -> None:
        """Positive: while collecting, targets are progress, not problems."""
        directory = write_evalset(["pl-001"], targets={"per_language": 10,
                                                       "heldout_per_language": 3})
        assert check_evalset(directory, expect_synthetic=True).ok


class TestReport:
    """Pins the checklist coverage and the logged summary."""

    def test_missing_checklist_tags(self, write_evalset: EvalsetWriter) -> None:
        """Positive: covered tags are left out, in checklist order."""
        directory = write_evalset([{"id": "pl-001", "tags": ["mode-onsite", "x"]}])
        missing = check_evalset(directory, expect_synthetic=True)\
            .missing_checklist_tags()
        assert missing == CHECKLIST_TAGS[1:]

    def test_logs_summary_and_problems(
        self, write_evalset: EvalsetWriter, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Negative: problems are logged at ERROR after the INFO summary."""
        directory = write_evalset()
        (directory / "raw" / "pl-001.txt").unlink()
        report = check_evalset(directory, expect_synthetic=True)
        with caplog.at_level(logging.INFO, logger="job_finder.evalset"):
            log_report(report)
        errors = [r.getMessage() for r in caplog.records if r.levelno == logging.ERROR]
        assert "Eval set 'test'" in caplog.records[0].getMessage()
        assert "pl: 1 dev + 0 held-out (target: 1, 0 of them held-out)" in caplog.text
        assert f"content hash: {content_hash(report.manifest)}" in caplog.text
        assert errors[-1] == "Eval set 'test' has 1 problem(s)"

    def test_full_coverage_logs_no_checklist_line(
        self, write_evalset: EvalsetWriter, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Positive: a set carrying every checklist tag logs no gap and no error."""
        directory = write_evalset([{"id": "pl-001", "tags": list(CHECKLIST_TAGS)}])
        with caplog.at_level(logging.INFO, logger="job_finder.evalset"):
            log_report(check_evalset(directory, expect_synthetic=True))
        assert "not covered" not in caplog.text
        assert not [r for r in caplog.records if r.levelno >= logging.ERROR]

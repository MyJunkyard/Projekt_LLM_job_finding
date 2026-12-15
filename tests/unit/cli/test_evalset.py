"""Unit tests for cli/evalset.py — which sets are checked, the report, exit codes."""

import logging
from pathlib import Path

import pytest

from job_finder.cli import main
from job_finder.evalset.manifest import CHECKLIST_TAGS, load_manifest
from tests.conftest import EvalsetWriter, write_config

_BOTH_SETS = "evalsets:\n  synthetic_dir: syn\n  real_dir: real\n"
_SYNTHETIC_ONLY = "evalsets:\n  synthetic_dir: syn\n  real_dir: null\n"


class TestEvalsetCheck:
    """Pins which eval sets `evalset check` checks and its exit codes."""

    def test_relative_dirs_resolve_against_config(
        self, tmp_path: Path, write_evalset: EvalsetWriter,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Positive: both sets, given relative to the config file, pass."""
        write_evalset(directory=tmp_path / "cfg" / "syn")
        write_evalset(directory=tmp_path / "cfg" / "real", synthetic=False)
        path = write_config(tmp_path / "cfg", _BOTH_SETS)
        with caplog.at_level(logging.INFO, logger="job_finder"):
            assert main(["--config", str(path), "evalset", "check"]) == 0
        assert caplog.text.count("Eval set 'test'") == 2

    def test_unconfigured_real_set_is_skipped_with_warning(
        self, tmp_path: Path, write_evalset: EvalsetWriter,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Positive: with real_dir null, only the synthetic set is checked."""
        write_evalset(directory=tmp_path / "syn")
        path = write_config(tmp_path, _SYNTHETIC_ONLY)
        with caplog.at_level(logging.WARNING, logger="job_finder.cli"):
            assert main(["--config", str(path), "evalset", "check"]) == 0
        assert "checking the synthetic set only" in caplog.text

    def test_selected_real_set_not_configured_exits_1(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Negative: --set real with real_dir null names the setting to fix."""
        path = write_config(tmp_path, "evalsets:\n  real_dir: null\n")
        with caplog.at_level(logging.ERROR, logger="job_finder.cli"):
            assert main(["--config", str(path), "evalset", "check", "--set",
                         "real"]) == 1
        assert "evalsets.real_dir is not set" in caplog.text

    @pytest.mark.parametrize(
        ("manifest_text", "expected"),
        [
            (None, "run `make init`"),
            ("postings: [unclosed\n", "Cannot load the synthetic eval set"),
            ("version: 1\n", "Field required"),
        ],
    )
    def test_unloadable_manifest_exits_1(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture,
        manifest_text: str | None, expected: str,
    ) -> None:
        """Negative: a missing, malformed or invalid manifest logs why."""
        (tmp_path / "syn").mkdir()
        if manifest_text is not None:
            (tmp_path / "syn" / "manifest.yaml").write_text(manifest_text,
                                                           encoding="utf-8")
        path = write_config(tmp_path, "evalsets:\n  synthetic_dir: syn\n")
        with caplog.at_level(logging.ERROR, logger="job_finder.cli"):
            assert main(["--config", str(path), "evalset", "check", "--set",
                         "synthetic"]) == 1
        assert expected in caplog.text

    def test_set_with_problems_exits_1(
        self, tmp_path: Path, write_evalset: EvalsetWriter
    ) -> None:
        """Negative: a file problem in one set fails the command."""
        directory = write_evalset(directory=tmp_path / "syn")
        (directory / "raw" / "pl-001.txt").unlink()
        path = write_config(tmp_path, _SYNTHETIC_ONLY)
        assert main(["--config", str(path), "evalset", "check"]) == 1


class TestReportLog:
    """Pins the logged summary of a checked set."""

    def test_logs_summary_and_problems(
        self, tmp_path: Path, write_evalset: EvalsetWriter,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Negative: problems are logged at ERROR after the INFO summary."""
        directory = write_evalset(directory=tmp_path / "syn")
        (directory / "raw" / "pl-001.txt").unlink()
        path = write_config(tmp_path, _SYNTHETIC_ONLY)
        with caplog.at_level(logging.INFO, logger="job_finder.cli"):
            assert main(["--config", str(path), "evalset", "check"]) == 1
        messages = [r.getMessage() for r in caplog.records if r.levelno == logging.INFO]
        errors = [r.getMessage() for r in caplog.records if r.levelno == logging.ERROR]
        assert "Eval set 'test'" in messages[0]
        assert "pl: 1 dev + 0 held-out (target: 1, 0 of them held-out)" in caplog.text
        assert (f"content hash: {load_manifest(directory).content_hash()}"
                in caplog.text)
        assert errors[-1] == "Eval set 'test' has 1 problem(s)"

    def test_full_coverage_logs_no_checklist_line(
        self, tmp_path: Path, write_evalset: EvalsetWriter,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Positive: a set carrying every checklist tag logs no gap and no error."""
        write_evalset([{"id": "pl-001", "tags": list(CHECKLIST_TAGS)}],
                      directory=tmp_path / "syn")
        path = write_config(tmp_path, _SYNTHETIC_ONLY)
        with caplog.at_level(logging.INFO, logger="job_finder.cli"):
            assert main(["--config", str(path), "evalset", "check"]) == 0
        assert "not covered" not in caplog.text
        assert not [r for r in caplog.records if r.levelno >= logging.ERROR]

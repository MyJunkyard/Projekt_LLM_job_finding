"""Functional tests for evalsets/synthetic — the committed set passes and covers CI."""

import shutil
from pathlib import Path

from job_finder.cli import main
from job_finder.common.types import Lang
from job_finder.evalset.check import check_evalset
from job_finder.evalset.manifest import EvalsetKind


def _synthetic_dir(repo_root: Path) -> Path:
    return repo_root / "evalsets" / "synthetic"


class TestSyntheticEvalset:
    """Pins that the committed synthetic set is valid and covers what CI needs."""

    def test_cli_check_passes(self, repo_root: Path, tmp_path: Path) -> None:
        """Positive: `evalset check --set synthetic` exits 0 on the committed set."""
        config = tmp_path / "params.yaml"
        config.write_text(
            f"evalsets:\n  synthetic_dir: {_synthetic_dir(repo_root).as_posix()}\n",
            encoding="utf-8",
        )
        assert main(["--config", str(config), "evalset", "check", "--set",
                     "synthetic"]) == 0

    def test_complete_and_covers_checklist(self, repo_root: Path) -> None:
        """Positive: every language and checklist tag, and a variant pair, appear."""
        report = check_evalset(_synthetic_dir(repo_root), EvalsetKind.SYNTHETIC)
        assert report.ok, report.problems
        assert report.manifest.complete
        assert report.missing_checklist_tags() == ()
        postings = report.manifest.postings
        assert {p.language for p in postings} == set(Lang)
        assert any(p.variant_of for p in postings)
        assert {Path(p.raw_file).suffix for p in postings} == {".html", ".txt"}

    def test_edited_copy_fails(self, repo_root: Path, tmp_path: Path) -> None:
        """Negative: changing one byte of a raw file in a copy fails the check."""
        copy = tmp_path / "synthetic"
        shutil.copytree(_synthetic_dir(repo_root), copy)
        raw = copy / "raw" / "pl-001.txt"
        raw.write_bytes(raw.read_bytes() + b" ")
        report = check_evalset(copy, EvalsetKind.SYNTHETIC)
        assert [p.split(":")[0] for p in report.problems] == ["pl-001"]

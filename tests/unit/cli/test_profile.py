"""Unit tests for cli/profile.py — the checks that run before connecting."""

import logging
from pathlib import Path

import pytest

from job_finder.cli import build_parser, main
from tests.conftest import write_config


class TestProfileCommandsWithoutDatabase:
    """Pins the profile command checks that run before connecting."""

    def test_yes_and_dry_run_exclude_each_other(self) -> None:
        """Negative: --yes and --dry-run together are an argument error."""
        with pytest.raises(SystemExit) as exc:
            build_parser().parse_args(["profile", "import", "p.yaml", "--yes",
                                       "--dry-run"])
        assert exc.value.code == 2

    def test_import_without_terminal_needs_yes(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Negative: with no terminal to ask in, import refuses without --yes."""
        path = write_config(tmp_path)
        with caplog.at_level(logging.ERROR, logger="job_finder.cli"):
            assert main(["--config", str(path), "profile", "import", "p.yaml"]) == 1
        assert "pass --yes" in caplog.text

    @pytest.mark.parametrize(
        ("content", "message"),
        [(None, "profile file not found"), (b"version: 1\n", "basics"),
         ("version: 1\nbasics: {location: Wrocław}\n".encode("cp1250"),
          "save it as UTF-8")],
    )
    def test_unreadable_file_exits_1(
        self,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
        content: bytes | None,
        message: str,
    ) -> None:
        """Negative: a missing, invalid or non-UTF-8 file fails before database work."""
        profile = tmp_path / "p.yaml"
        if content is not None:
            profile.write_bytes(content)
        with caplog.at_level(logging.ERROR, logger="job_finder.cli"):
            assert main(["--config", str(write_config(tmp_path)), "profile", "import",
                         str(profile), "--yes"]) == 1
        assert "Cannot load the profile file" in caplog.text and message in caplog.text

    def test_export_without_password_exits_1(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Negative: export needs the database password."""
        with caplog.at_level(logging.ERROR, logger="job_finder.cli"):
            assert main(["--config", str(write_config(tmp_path)), "profile", "export",
                         "p.yaml"]) == 1
        assert "JOB_FINDER_DB_PASSWORD is not set" in caplog.text

    @pytest.mark.parametrize(
        ("answer", "expected"),
        [("y", True), (" YES ", True), ("n", False), ("", False)],
    )
    def test_confirm_answers(
        self, monkeypatch: pytest.MonkeyPatch, answer: str, expected: bool
    ) -> None:
        """Positive: only y or yes (any case) confirms."""
        from job_finder.cli.profile import _confirm

        monkeypatch.setattr("builtins.input", lambda prompt: answer)
        assert _confirm("? ") is expected

    def test_confirm_at_end_of_input_is_no(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Negative: a closed input stream counts as no."""
        from job_finder.cli.profile import _confirm

        def closed(prompt: str) -> str:
            raise EOFError

        monkeypatch.setattr("builtins.input", closed)
        assert _confirm("? ") is False

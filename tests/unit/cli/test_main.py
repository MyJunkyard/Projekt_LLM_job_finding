"""Unit tests for cli/__init__.py — argument parsing, config handling, dispatch."""

import logging
import os
import runpy
import sys
from pathlib import Path

import pytest

from job_finder.cli import build_parser, main
from job_finder.common.logsetup import remove_handlers
from job_finder.config.loader import CONFIG_ENV_VAR
from tests.conftest import write_config


class TestBuildParser:
    """Pins the global options and the required command."""

    def test_parses_global_config_and_command(self) -> None:
        """Positive: --config goes before the command."""
        args = build_parser().parse_args(["--config", "x.yaml", "check-config"])
        assert (args.config, args.command) == ("x.yaml", "check-config")

    @pytest.mark.parametrize("argv", [[], ["no-such-command"]])
    def test_missing_or_unknown_command_exits_2(self, argv: list[str]) -> None:
        """Negative: a command is required and must be known."""
        with pytest.raises(SystemExit) as exc:
            build_parser().parse_args(argv)
        assert exc.value.code == 2


class TestMain:
    """Pins config loading, the exported env var and exit codes."""

    def test_check_config_succeeds(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Positive: a valid config gives exit code 0 and a confirmation log."""
        path = write_config(tmp_path)
        with caplog.at_level(logging.INFO, logger="job_finder.cli"):
            assert main(["--config", str(path), "check-config"]) == 0
        assert f"Config valid: {path.resolve()}" in caplog.text

    def test_uses_params_yaml_in_cwd_by_default(self, tmp_path: Path) -> None:
        """Positive: without --config or env var, ./params.yaml is used."""
        write_config(tmp_path)
        assert main(["check-config"]) == 0

    def test_exports_absolute_config_path(self, tmp_path: Path) -> None:
        """Positive: the resolved path is exported for subprocesses."""
        write_config(tmp_path)
        main(["--config", "params.yaml", "check-config"])
        assert os.environ[CONFIG_ENV_VAR] == str((tmp_path / "params.yaml").resolve())

    def test_applies_configured_level(self, tmp_path: Path) -> None:
        """Positive: the config's log level is applied to the package logger."""
        main(["--config", str(write_config(tmp_path, "logging:\n  level: WARNING\n")),
              "check-config"])
        assert logging.getLogger("job_finder").level == logging.WARNING

    def test_log_file_relative_to_the_config(self, tmp_path: Path) -> None:
        """Positive: logging.file, relative to the config's directory, gets the log."""
        path = write_config(tmp_path / "conf", "logging:\n  file: out/app.log\n")
        assert main(["--config", str(path), "check-config"]) == 0
        remove_handlers()
        log_text = (tmp_path / "conf" / "out" / "app.log").read_text(encoding="utf-8")
        assert "Config valid" in log_text

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            (None, "run `make init`"),
            ("logging: [unclosed\n", "Cannot load config"),
            ("logging:\n  level: LOUD\n", "level"),
        ],
    )
    def test_bad_config_exits_1_with_reason(
        self,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
        text: str | None,
        expected: str,
    ) -> None:
        """Negative: missing, malformed or invalid config logs why and exits 1."""
        path = tmp_path / "params.yaml"
        if text is not None:
            path.write_text(text, encoding="utf-8")
        with caplog.at_level(logging.ERROR, logger="job_finder.cli"):
            assert main(["--config", str(path), "check-config"]) == 1
        assert expected in caplog.text


class TestModuleEntryPoint:
    """Pins that python -m job_finder runs main() and exits with its code."""

    def test_python_m_exits_with_main_code(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Positive: exit code 0 for a valid config."""
        monkeypatch.setattr(
            sys, "argv", ["job_finder", "--config", str(write_config(tmp_path)),
                          "check-config"]
        )
        with pytest.raises(SystemExit) as exc:
            runpy.run_module("job_finder", run_name="__main__")
        assert exc.value.code == 0

    def test_python_m_without_config_exits_1(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Negative: exit code 1 when ./params.yaml is missing."""
        monkeypatch.setattr(sys, "argv", ["job_finder", "check-config"])
        with pytest.raises(SystemExit) as exc:
            runpy.run_module("job_finder", run_name="__main__")
        assert exc.value.code == 1

"""Unit tests for config/loader.py — config path precedence, loading, validation."""

import os
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from job_finder.config.loader import (
    CONFIG_ENV_VAR,
    DEFAULT_CONFIG_NAME,
    load_config,
    resolve_config_path,
)
from job_finder.config.models import AppConfig


def _write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


class TestResolveConfigPath:
    """Pins the order: explicit path, then the env var, then ./params.yaml."""

    def test_explicit_path_wins_over_env(self, tmp_path: Path) -> None:
        """Positive: an explicit path is used even when the env var is set."""
        os.environ[CONFIG_ENV_VAR] = str(tmp_path / "from_env.yaml")
        assert resolve_config_path(tmp_path / "cli.yaml") == tmp_path / "cli.yaml"

    def test_env_var_used_without_explicit_path(self, tmp_path: Path) -> None:
        """Positive: the env var names the file when no path is given."""
        os.environ[CONFIG_ENV_VAR] = str(tmp_path / "from_env.yaml")
        assert resolve_config_path() == tmp_path / "from_env.yaml"

    @pytest.mark.parametrize("env_value", [None, ""])
    def test_falls_back_to_default_name(self, env_value: str | None) -> None:
        """Negative: an unset or empty env var falls back to ./params.yaml."""
        if env_value is not None:
            os.environ[CONFIG_ENV_VAR] = env_value
        assert resolve_config_path() == Path(DEFAULT_CONFIG_NAME)


class TestLoadConfig:
    """Pins loading, defaults and the errors for bad files."""

    def test_loads_valid_file(self, tmp_path: Path) -> None:
        """Positive: a valid file loads into AppConfig with its values."""
        path = _write(tmp_path / "params.yaml", "logging:\n  level: DEBUG\n")
        assert load_config(path).logging.level == "DEBUG"

    def test_empty_file_gives_defaults(self, tmp_path: Path) -> None:
        """Positive: an empty file yields the defaults, placed by the file."""
        assert load_config(_write(tmp_path / "params.yaml", "")) == (
            AppConfig().resolved(tmp_path.resolve())
        )

    def test_relative_paths_resolve_against_the_config_dir(
        self, tmp_path: Path
    ) -> None:
        """Positive: paths are relative to the file, not to the working directory."""
        conf = tmp_path / "conf"
        conf.mkdir()
        config = load_config(_write(conf / "params.yaml", (
            "logging:\n  file: logs/app.log\n"
            "evalsets:\n  synthetic_dir: syn\n  real_dir: ../real\n"
        )))
        base = conf.resolve()
        assert config.logging.file == base / "logs" / "app.log"
        assert config.evalsets.synthetic_dir == base / "syn"
        assert config.evalsets.real_dir == base / ".." / "real"

    def test_absolute_paths_and_null_stay(self, tmp_path: Path) -> None:
        """Positive: absolute paths are kept; null stays null."""
        elsewhere = (tmp_path / "elsewhere").resolve()
        config = load_config(_write(tmp_path / "params.yaml", (
            f"evalsets:\n  synthetic_dir: {elsewhere.as_posix()}\n  real_dir: null\n"
        )))
        assert config.evalsets.synthetic_dir == elsewhere
        assert config.evalsets.real_dir is None
        assert config.logging.file is None

    def test_missing_file_names_the_fix(self, tmp_path: Path) -> None:
        """Negative: a missing file raises FileNotFoundError naming make init."""
        with pytest.raises(FileNotFoundError, match="run `make init`"):
            load_config(tmp_path / "absent.yaml")

    def test_invalid_yaml_raises(self, tmp_path: Path) -> None:
        """Negative: malformed YAML propagates yaml.YAMLError."""
        with pytest.raises(yaml.YAMLError):
            load_config(_write(tmp_path / "params.yaml", "logging: [unclosed\n"))

    @pytest.mark.parametrize(
        "text",
        [
            "unknown_section: {}\n",
            "logging:\n  level: LOUD\n",
            "logging:\n  levle: INFO\n",
            "- a list\n",
        ],
    )
    def test_schema_violations_raise(self, tmp_path: Path, text: str) -> None:
        """Negative: unknown keys, bad values and a non-mapping fail validation."""
        with pytest.raises(ValidationError):
            load_config(_write(tmp_path / "params.yaml", text))


class TestConfigTemplate:
    """Pins invariants of the committed params.example.yaml."""

    def test_template_loads(self, repo_root: Path) -> None:
        """Positive: the template validates against AppConfig."""
        load_config(repo_root / "params.example.yaml")

    def test_template_lists_every_section(self, repo_root: Path) -> None:
        """Positive: every top-level config section appears in the template."""
        raw = yaml.safe_load(
            (repo_root / "params.example.yaml").read_text(encoding="utf-8")
        )
        assert set(raw) == set(AppConfig.model_fields)

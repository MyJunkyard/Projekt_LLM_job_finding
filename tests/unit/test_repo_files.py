"""Unit tests for repo files — values that must agree across Compose, CI and config."""

from pathlib import Path
from typing import Any

import yaml

from job_finder.config.loader import load_config


def _yaml(path: Path) -> Any:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


class TestPostgresSettingsAgree:
    """Pins that local Docker, CI and the config template describe one Postgres."""

    def test_compose_and_ci_use_same_image(self, repo_root: Path) -> None:
        """Positive: the CI service container runs the Compose image."""
        compose = _yaml(repo_root / "docker-compose.yml")
        ci = _yaml(repo_root / ".github" / "workflows" / "ci.yml")
        ci_image = ci["jobs"]["lint-and-test"]["services"]["postgres"]["image"]
        assert compose["services"]["db"]["image"] == ci_image

    def test_template_port_matches_compose_host_port(self, repo_root: Path) -> None:
        """Positive: the config template points at Compose's published port."""
        compose = _yaml(repo_root / "docker-compose.yml")
        published = {p.rsplit(":", 2)[-2] for p in compose["services"]["db"]["ports"]}
        port = load_config(repo_root / "params.example.yaml").database.port
        assert published == {str(port)}

    def test_compose_binds_to_localhost_only(self, repo_root: Path) -> None:
        """Negative: Postgres is never published on all interfaces."""
        compose = _yaml(repo_root / "docker-compose.yml")
        ports = compose["services"]["db"]["ports"]
        assert all(p.startswith("127.0.0.1:") for p in ports)

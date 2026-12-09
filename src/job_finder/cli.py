"""job_finder/cli.py — Command-line interface: ``python -m job_finder``.

One entry point for every command. Usage::

    python -m job_finder [--config PATH] <command> [options]

:func:`main` parses the arguments, chooses the config file (see
:func:`job_finder.config.loader.resolve_config_path`), exports its absolute
path in ``JOB_FINDER_CONFIG`` so subprocesses inherit it, loads and validates
it, configures logging, and runs the command. The Makefile and CI call the
same commands.
"""

import argparse
import logging
import os
from collections.abc import Callable, Sequence
from pathlib import Path

import yaml
from pydantic import ValidationError

from job_finder.common.logsetup import setup_logging
from job_finder.config.loader import CONFIG_ENV_VAR, load_config, resolve_config_path
from job_finder.config.models import AppConfig

MODULE_LOGGER_NAME = "job_finder.cli"
logger = logging.getLogger(MODULE_LOGGER_NAME)

#: Signature of a command handler: the loaded config and its path in, an exit
#: code out.
CommandHandler = Callable[[AppConfig, Path], int]


def _check_config(config: AppConfig, config_path: Path) -> int:
    """Report that the config loaded and validated.

    Args:
        config: The loaded config.
        config_path: Where it was loaded from.

    Returns:
        Exit code 0.
    """
    logger.info("Config valid: %s (log level %s)", config_path, config.logging.level)
    return 0


#: Command name → handler and one-line help.
COMMANDS: dict[str, tuple[CommandHandler, str]] = {
    "check-config": (_check_config, "load and validate the config file, then exit"),
}


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser with one subcommand per command.

    Returns:
        The parser. A command is required.
    """
    parser = argparse.ArgumentParser(
        prog="python -m job_finder",
        description="Find job offers and tailor application documents.",
    )
    parser.add_argument(
        "--config",
        metavar="PATH",
        help=f"config file (default: ${CONFIG_ENV_VAR}, then ./params.yaml)",
    )
    subparsers = parser.add_subparsers(dest="command", required=True,
                                       metavar="<command>")
    for name, (_, help_text) in COMMANDS.items():
        subparsers.add_parser(name, help=help_text, description=help_text)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run one CLI command.

    Args:
        argv: Arguments without the program name. ``None`` reads
            ``sys.argv``.

    Returns:
        The process exit code: 0 on success, 1 if the config can't be loaded,
        otherwise the command's own code. Argument errors exit with code 2
        through ``SystemExit``.
    """
    args = build_parser().parse_args(argv)
    setup_logging(None)

    config_path = resolve_config_path(args.config).resolve()
    os.environ[CONFIG_ENV_VAR] = str(config_path)
    try:
        config = load_config(config_path)
    except (FileNotFoundError, yaml.YAMLError, ValidationError) as e:
        logger.error("Cannot load config: %s", e)
        return 1

    setup_logging(config.logging)
    handler, _ = COMMANDS[args.command]
    return handler(config, config_path)

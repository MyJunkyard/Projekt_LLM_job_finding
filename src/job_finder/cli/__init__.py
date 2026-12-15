"""job_finder/cli — Command-line interface: ``python -m job_finder``.

One entry point for every command. Usage::

    python -m job_finder [--config PATH] <command> [options]

:func:`main` parses the arguments, chooses the config file (see
:func:`job_finder.config.loader.resolve_config_path`), exports its absolute
path in ``JOB_FINDER_CONFIG`` so subprocesses inherit it, loads and validates
it, configures logging, and runs the command's handler. Errors every command
can hit (no database password, a database error such as Postgres not
running) are reported here. The Makefile and CI call the same commands.

Commands:

- ``check-config``: load and validate the config.
- ``db …`` (:mod:`.db`): migrate, write and check schema migrations.
- ``evalset check`` (:mod:`.evalset`): check the eval sets.
- ``profile import`` / ``profile export`` (:mod:`.profile`): move the master
  profile between its file and the database.

Each command group is a module with a ``register`` function that adds its
subcommands; a new group is a new module listed in :data:`_GROUPS`.
"""

import argparse
import logging
import os
from collections.abc import Callable, Sequence
from pathlib import Path

from sqlalchemy.exc import OperationalError

from job_finder.cli import db, evalset, profile
from job_finder.common.logsetup import setup_logging
from job_finder.common.yamlio import LOAD_ERRORS
from job_finder.config.loader import CONFIG_ENV_VAR, load_config, resolve_config_path
from job_finder.config.models import AppConfig
from job_finder.db.engine import PASSWORD_ENV_VAR, MissingPasswordError

MODULE_LOGGER_NAME = "job_finder.cli"
logger = logging.getLogger(MODULE_LOGGER_NAME)

#: Signature of a command handler: parsed arguments, the loaded config and the
#: config file's path in, an exit code out.
CommandHandler = Callable[[argparse.Namespace, AppConfig, Path], int]

#: The command groups, in the order ``--help`` lists them.
_GROUPS = (db, evalset, profile)


def _check_config(
    args: argparse.Namespace, config: AppConfig, config_path: Path
) -> int:
    """Report that the config loaded and validated."""
    logger.info("Config valid: %s (log level %s)", config_path, config.logging.level)
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser; each leaf command sets a ``handler`` default.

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
    commands = parser.add_subparsers(dest="command", required=True,
                                     metavar="<command>")
    check = commands.add_parser("check-config",
                                help="load and validate the config file, then exit")
    check.set_defaults(handler=_check_config)
    for group in _GROUPS:
        group.register(commands)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run one CLI command.

    Args:
        argv: Arguments without the program name. ``None`` reads
            ``sys.argv``.

    Returns:
        The process exit code: 0 on success; 1 if the config can't be loaded,
        the database password is missing or the database reports an error
        (e.g. it isn't running); otherwise the command's own code. Argument
        errors exit with code 2 through ``SystemExit``.
    """
    args = build_parser().parse_args(argv)
    setup_logging(None)

    config_path = resolve_config_path(args.config).resolve()
    os.environ[CONFIG_ENV_VAR] = str(config_path)
    try:
        config = load_config(config_path)
    except LOAD_ERRORS as e:
        logger.error("Cannot load config: %s", e)
        return 1

    setup_logging(config.logging)
    handler: CommandHandler = args.handler
    try:
        return handler(args, config, config_path)
    except MissingPasswordError as e:
        logger.error("Cannot connect to the database: %s", e)
        return 1
    except OperationalError as e:
        # Not only a refused connection: also a lost one, a timeout, a full disk.
        logger.error(
            "Database error at %s:%d: %s. If Postgres isn't running, start it "
            "with `make up`; if the password is refused, check that %s matches "
            "secrets/.env",
            config.database.host,
            config.database.port,
            str(e.orig or e).strip(),
            PASSWORD_ENV_VAR,
        )
        return 1

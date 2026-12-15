"""job_finder/cli/profile.py — The ``profile`` commands: import and export.

- ``profile import PATH [--yes | --dry-run]``: load a profile file into the
  database; shows the changes and asks before writing.
- ``profile export PATH``: write the profile from the database to a file.

The flows are in :mod:`job_finder.profile.importer`; this module owns the
terminal side: the log of the plan, the question, and the commit.
"""

import argparse
import logging
import sys
from pathlib import Path

from sqlalchemy.exc import IntegrityError

from job_finder.common.yamlio import LOAD_ERRORS
from job_finder.config.models import AppConfig
from job_finder.db.engine import session_scope
from job_finder.profile import importer
from job_finder.profile.changes import ImportPlan, ProfileImportError
from job_finder.profile.repository import EmptyProfileError

MODULE_LOGGER_NAME = "job_finder.cli.profile"
logger = logging.getLogger(MODULE_LOGGER_NAME)


def _confirm(prompt: str) -> bool:
    """Ask a yes/no question on the terminal; anything but yes is no."""
    try:
        return input(prompt).strip().lower() in ("y", "yes")
    except EOFError:
        return False


def _log_plan(plan: ImportPlan) -> None:
    """Log the planned changes, and translations that need an update."""
    for change in plan.changes:
        logger.info("  %s", change.describe())
    for stale in plan.stale:
        logger.warning(
            "  %s text was translated from an older en text; update it and set "
            "its status to reviewed",
            stale,
        )
    logger.info("%d change(s), %d stale translation(s)",
                len(plan.changes), len(plan.stale))


def _import(args: argparse.Namespace, config: AppConfig, config_path: Path) -> int:
    """Plan an import, show it, ask, then write it in one transaction.

    The database checks the rows as they are written and at commit; a refusal
    at either point rolls the whole import back.
    """
    if not (args.yes or args.dry_run or sys.stdin.isatty()):
        logger.error("profile import asks before writing; run it in a terminal, "
                     "or pass --yes (or --dry-run to only see the changes)")
        return 1
    try:
        profile_file = importer.read_file(Path(args.path))
    except LOAD_ERRORS as e:
        logger.error("Cannot load the profile file %s: %s", args.path, e)
        return 1
    with session_scope(config.database) as session:
        try:
            plan = importer.plan_file_import(session, profile_file)
        except ProfileImportError as e:
            logger.error("Cannot import %s: %s", args.path, e)
            return 1
        _log_plan(plan)
        if not plan.changes:
            logger.info("The database already matches %s", args.path)
            return 0
        if args.dry_run:
            logger.info("Dry run: nothing written")
            return 0
        if not args.yes and not _confirm("Write these changes? [y/N] "):
            logger.info("Nothing written")
            return 0
        try:
            importer.apply_import(session, plan)
            session.commit()
        except IntegrityError as e:
            logger.error("The database rejected the import: %s", str(e.orig).strip())
            return 1
    logger.info("Imported %s", args.path)
    if plan.new_ids:
        logger.info("New roles or items got IDs (%s); run `python -m job_finder "
                    "profile export %s` to write them into the file",
                    ", ".join(plan.new_ids), args.path)
    return 0


def _export(args: argparse.Namespace, config: AppConfig, config_path: Path) -> int:
    """Write the live profile to a file, keeping a differing old file as .bak."""
    target = Path(args.path)
    try:
        with session_scope(config.database) as session:
            backup = importer.export_file(session, target)
    except EmptyProfileError as e:
        logger.error("Nothing to export: %s", e)
        return 1
    if backup is not None:
        logger.warning("%s had other content; kept it as %s", target, backup)
    logger.info("Exported the profile to %s", target)
    return 0


def register(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Add the ``profile`` command and its subcommands."""
    profile = commands.add_parser("profile", help="edit the master profile")
    subcommands = profile.add_subparsers(dest="profile_command", required=True,
                                         metavar="<profile-command>")
    load = subcommands.add_parser("import",
                                  help="load a profile file into the database")
    load.add_argument("path", help="the profile YAML file")
    answer = load.add_mutually_exclusive_group()
    answer.add_argument("--yes", action="store_true", help="write without asking")
    answer.add_argument("--dry-run", action="store_true",
                        help="only show the changes")
    load.set_defaults(handler=_import)

    export = subcommands.add_parser(
        "export", help="write the profile from the database to a file"
    )
    export.add_argument("path", help="the profile YAML file to write")
    export.set_defaults(handler=_export)

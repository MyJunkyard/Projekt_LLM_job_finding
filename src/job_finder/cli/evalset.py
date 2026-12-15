"""job_finder/cli/evalset.py — The ``evalset`` commands.

- ``evalset check [--set synthetic|real]``: check the eval sets against their
  manifests (default: every configured set).

The checks are in :mod:`job_finder.evalset.check`.
"""

import argparse
import logging
from pathlib import Path

from job_finder.common.yamlio import LOAD_ERRORS
from job_finder.config.models import AppConfig
from job_finder.evalset.check import check_evalset, log_report

MODULE_LOGGER_NAME = "job_finder.cli.evalset"
logger = logging.getLogger(MODULE_LOGGER_NAME)


def _evalset_dirs(
    selected: str | None, config: AppConfig, config_path: Path
) -> dict[str, Path | None]:
    """Map each set to check to its directory (``None``: not configured)."""
    base = config_path.parent
    sets = config.evalsets
    dirs: dict[str, Path | None] = {
        "synthetic": base / sets.synthetic_dir,
        "real": None if sets.real_dir is None else base / sets.real_dir,
    }
    if selected is not None:
        return {selected: dirs[selected]}
    if dirs["real"] is None:
        logger.warning("evalsets.real_dir is not set; checking the synthetic set only")
        del dirs["real"]
    return dirs


def _check(args: argparse.Namespace, config: AppConfig, config_path: Path) -> int:
    """Check the selected eval sets; fail if any has a problem."""
    failed = False
    for name, directory in _evalset_dirs(args.set, config, config_path).items():
        if directory is None:
            logger.error(
                "evalsets.real_dir is not set in %s; set it to data/evalsets/real",
                config_path,
            )
            failed = True
            continue
        try:
            report = check_evalset(directory, expect_synthetic=name == "synthetic")
        except LOAD_ERRORS as e:
            logger.error("Cannot load the %s eval set: %s", name, e)
            failed = True
            continue
        log_report(report)
        failed = failed or not report.ok
    return 1 if failed else 0


def register(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Add the ``evalset`` command and its subcommands."""
    evalset = commands.add_parser("evalset", help="work with the eval sets")
    subcommands = evalset.add_subparsers(dest="evalset_command", required=True,
                                         metavar="<evalset-command>")
    check = subcommands.add_parser(
        "check", help="check eval sets against their manifests"
    )
    check.add_argument("--set", choices=("synthetic", "real"),
                       help="check only this set (default: all configured)")
    check.set_defaults(handler=_check)

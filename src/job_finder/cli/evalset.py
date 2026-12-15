"""job_finder/cli/evalset.py — The ``evalset`` commands.

- ``evalset check [--set synthetic|real]``: check the eval sets against their
  manifests (default: every configured set).

The checks are in :mod:`job_finder.evalset.check`; this module logs their
report: the counts, the checklist gaps, the content hash that eval runs record
as the set's version, and the problems.
"""

import argparse
import logging
from pathlib import Path

from job_finder.common.types import Lang
from job_finder.common.yamlio import LOAD_ERRORS
from job_finder.config.models import AppConfig
from job_finder.evalset.check import EvalsetReport, check_evalset
from job_finder.evalset.manifest import EvalsetKind, Split

MODULE_LOGGER_NAME = "job_finder.cli.evalset"
logger = logging.getLogger(MODULE_LOGGER_NAME)


def _evalset_dirs(
    selected: EvalsetKind | None, config: AppConfig
) -> dict[EvalsetKind, Path | None]:
    """Map each set to check to its directory (``None``: not configured)."""
    dirs: dict[EvalsetKind, Path | None] = {
        EvalsetKind.SYNTHETIC: config.evalsets.synthetic_dir,
        EvalsetKind.REAL: config.evalsets.real_dir,
    }
    if selected is not None:
        return {selected: dirs[selected]}
    if dirs[EvalsetKind.REAL] is None:
        logger.warning("evalsets.real_dir is not set; checking the synthetic set only")
        del dirs[EvalsetKind.REAL]
    return dirs


def _check(args: argparse.Namespace, config: AppConfig, config_path: Path) -> int:
    """Check the selected eval sets; fail if any has a problem."""
    failed = False
    for kind, directory in _evalset_dirs(args.set, config).items():
        if directory is None:
            logger.error(
                "evalsets.real_dir is not set in %s; set it to data/evalsets/real",
                config_path,
            )
            failed = True
            continue
        try:
            report = check_evalset(directory, kind)
        except LOAD_ERRORS as e:
            logger.error("Cannot load the %s eval set: %s", kind, e)
            failed = True
            continue
        _log_report(report)
        failed = failed or not report.ok
    return 1 if failed else 0


def _log_report(report: EvalsetReport) -> None:
    """Log a report: the summary at INFO, the problems at ERROR."""
    manifest = report.manifest
    counts = report.counts()
    logger.info(
        "Eval set %r at %s: %d postings, %s",
        manifest.name,
        report.directory,
        len(manifest.postings),
        "complete" if manifest.complete else "collection in progress",
    )
    for language in Lang:
        dev = counts.get((language, Split.DEV), 0)
        heldout = counts.get((language, Split.HELDOUT), 0)
        logger.info(
            "  %s: %d dev + %d held-out (target: %d, %d of them held-out)",
            language,
            dev,
            heldout,
            manifest.targets.per_language,
            manifest.targets.heldout_per_language,
        )
    missing = report.missing_checklist_tags()
    if missing:
        logger.info("  checklist tags not covered yet: %s", ", ".join(missing))
    logger.info("  content hash: %s", manifest.content_hash())
    for problem in report.problems:
        logger.error("  %s", problem)
    if report.problems:
        logger.error("Eval set %r has %d problem(s)", manifest.name,
                     len(report.problems))


def register(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Add the ``evalset`` command and its subcommands."""
    evalset = commands.add_parser("evalset", help="work with the eval sets")
    subcommands = evalset.add_subparsers(dest="evalset_command", required=True,
                                         metavar="<evalset-command>")
    check = subcommands.add_parser(
        "check", help="check eval sets against their manifests"
    )
    check.add_argument("--set", type=EvalsetKind, choices=list(EvalsetKind),
                       help="check only this set (default: all configured)")
    check.set_defaults(handler=_check)

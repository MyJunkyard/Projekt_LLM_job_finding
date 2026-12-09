"""job_finder/evalset/main.py — Check an eval set against its manifest and report it.

:func:`check_evalset` loads the manifest (format rules are in
:mod:`job_finder.evalset.manifest`), then checks the raw files: each listed
file exists and matches its sha256, and ``raw/`` holds no unlisted files. A set
marked ``complete`` must also meet its targets. All problems are collected, so
one run shows everything to fix. :func:`log_report` logs the counts per
language and split, the checklist tags not covered yet, and the set's content
hash, which eval runs record as the eval-set version.
"""

import hashlib
import logging
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from job_finder.evalset.manifest import (
    CHECKLIST_TAGS,
    LANGUAGES,
    RAW_DIR,
    Language,
    Manifest,
    Split,
    load_manifest,
)

MODULE_LOGGER_NAME = "job_finder.evalset.main"
logger = logging.getLogger(MODULE_LOGGER_NAME)


def file_sha256(path: Path) -> str:
    """Return the hex sha256 of a file's bytes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def content_hash(manifest: Manifest) -> str:
    """Return the eval-set version: a hash of the manifest's content.

    The manifest pins every raw file by sha256, so once
    :func:`check_evalset` passes, this hash covers the raw files too. It
    ignores YAML formatting and comments.
    """
    return hashlib.sha256(manifest.model_dump_json().encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class EvalsetReport:
    """The result of checking one eval set.

    Attributes:
        directory: The eval-set directory.
        manifest: The validated manifest.
        problems: Everything that makes the set invalid; empty if it passes.
    """

    directory: Path
    manifest: Manifest
    problems: tuple[str, ...]

    @property
    def ok(self) -> bool:
        """True if the set has no problems."""
        return not self.problems

    def counts(self) -> dict[tuple[Language, Split], int]:
        """Return the number of postings per (language, split)."""
        return dict(Counter((p.language, p.split) for p in self.manifest.postings))

    def missing_checklist_tags(self) -> tuple[str, ...]:
        """Return the checklist tags that no posting carries yet."""
        used = {tag for posting in self.manifest.postings for tag in posting.tags}
        return tuple(tag for tag in CHECKLIST_TAGS if tag not in used)


def _file_problems(directory: Path, manifest: Manifest) -> list[str]:
    problems = []
    listed = set()
    for posting in manifest.postings:
        path = directory / posting.raw_file
        listed.add(path.name)
        if not path.is_file():
            problems.append(f"{posting.id}: raw file {posting.raw_file} not found")
            continue
        actual = file_sha256(path)
        if actual != posting.sha256:
            problems.append(
                f"{posting.id}: sha256 of {posting.raw_file} is {actual}, the "
                f"manifest says {posting.sha256}; if the file change is "
                "intended, update the manifest"
            )
    raw_dir = directory / RAW_DIR
    if raw_dir.is_dir():
        for path in sorted(raw_dir.iterdir()):
            if path.name not in listed and not path.name.startswith("."):
                problems.append(f"{RAW_DIR}/{path.name} is not listed in the manifest")
    return problems


def _target_problems(manifest: Manifest) -> list[str]:
    problems = []
    targets = manifest.targets
    for language in LANGUAGES:
        postings = [p for p in manifest.postings if p.language == language]
        heldout = sum(p.split == "heldout" for p in postings)
        if len(postings) < targets.per_language:
            problems.append(
                f"{language}: {len(postings)} postings, a complete set needs "
                f"{targets.per_language}"
            )
        if heldout < targets.heldout_per_language:
            problems.append(
                f"{language}: {heldout} held-out postings, a complete set needs "
                f"{targets.heldout_per_language}"
            )
    return problems


def check_evalset(directory: Path, *, expect_synthetic: bool) -> EvalsetReport:
    """Check an eval set's manifest and raw files.

    Args:
        directory: The eval-set directory.
        expect_synthetic: True for the synthetic set, False for the real one.
            A manifest whose ``synthetic`` flag disagrees is a problem, so
            the two sets can't be swapped by a config mistake.

    Returns:
        The report; ``report.ok`` is False if anything is wrong.

    Raises:
        FileNotFoundError: The manifest doesn't exist.
        yaml.YAMLError: The manifest isn't valid YAML.
        pydantic.ValidationError: The manifest doesn't match the format.
    """
    manifest = load_manifest(directory)
    problems = []
    if manifest.synthetic != expect_synthetic:
        expected = "synthetic" if expect_synthetic else "real"
        problems.append(
            f"manifest says synthetic: {str(manifest.synthetic).lower()}, but "
            f"it is configured as the {expected} set"
        )
    problems += _file_problems(directory, manifest)
    if manifest.complete:
        problems += _target_problems(manifest)
    return EvalsetReport(directory, manifest, tuple(problems))


def log_report(report: EvalsetReport) -> None:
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
    for language in LANGUAGES:
        dev = counts.get((language, "dev"), 0)
        heldout = counts.get((language, "heldout"), 0)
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
    logger.info("  content hash: %s", content_hash(manifest))
    for problem in report.problems:
        logger.error("  %s", problem)
    if report.problems:
        logger.error("Eval set %r has %d problem(s)", manifest.name,
                     len(report.problems))

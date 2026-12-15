"""job_finder/evalset/check.py — Check an eval set against its manifest.

:func:`check_evalset` loads the manifest (format rules are in
:mod:`job_finder.evalset.manifest`), then checks the raw files: each listed
file exists and matches its sha256, and ``raw/`` holds no unlisted files. A set
marked ``complete`` must also meet its targets. All problems are collected, so
one run shows everything to fix. The :class:`EvalsetReport` also gives the
counts per language and split and the checklist tags not covered yet; the CLI
logs them.
"""

import logging
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from job_finder.common.hashing import file_sha256
from job_finder.common.types import Lang
from job_finder.evalset.manifest import (
    CHECKLIST_TAGS,
    RAW_DIR,
    EvalsetKind,
    Manifest,
    Split,
    load_manifest,
)

MODULE_LOGGER_NAME = "job_finder.evalset.check"
logger = logging.getLogger(MODULE_LOGGER_NAME)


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

    def counts(self) -> dict[tuple[Lang, Split], int]:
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
    for language in Lang:
        postings = [p for p in manifest.postings if p.language == language]
        heldout = sum(p.split == Split.HELDOUT for p in postings)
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


def check_evalset(directory: Path, kind: EvalsetKind) -> EvalsetReport:
    """Check an eval set's manifest and raw files.

    Args:
        directory: The eval-set directory.
        kind: Which set the directory is configured as. A manifest whose
            ``synthetic`` flag disagrees is a problem, so the two sets can't
            be swapped by a config mistake.

    Returns:
        The report; ``report.ok`` is False if anything is wrong.

    Raises:
        FileNotFoundError: The manifest doesn't exist.
        UnreadableFileError: The manifest isn't UTF-8 text or can't be read.
        yaml.YAMLError: The manifest isn't valid YAML.
        pydantic.ValidationError: The manifest doesn't match the format.
    """
    manifest = load_manifest(directory)
    problems = []
    if manifest.synthetic != kind.is_synthetic:
        problems.append(
            f"manifest says synthetic: {str(manifest.synthetic).lower()}, but "
            f"it is configured as the {kind} set"
        )
    problems += _file_problems(directory, manifest)
    if manifest.complete:
        problems += _target_problems(manifest)
    logger.debug("Checked the %s eval set at %s: %d problem(s)", kind, directory,
                 len(problems))
    return EvalsetReport(directory, manifest, tuple(problems))


"""job_finder/evalset/manifest.py — The eval-set manifest format and its loader.

An eval set is a directory that holds ``manifest.yaml`` and the posting texts
in ``raw/``::

    <set>/
      manifest.yaml
      raw/pl-001.txt
      raw/en-002.html

The manifest lists every posting with its language, source, split and the
sha256 of its raw file. The committed synthetic set and the local real set use
the same format; :class:`EvalsetKind` names the two. The models here check
everything that can be checked without
reading the raw files: id format, unique ids, variant pairs, and that synthetic
and real postings don't mix. :mod:`job_finder.evalset.check` checks the files.
:meth:`Manifest.content_hash` is the set's version.
"""

from datetime import date
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Annotated, Literal, Self

from pydantic import Field, StringConstraints, model_validator

from job_finder.common.hashing import model_hash
from job_finder.common.models import FrozenModel, check_unique
from job_finder.common.types import Lang, NonEmpty, Sha256, Slug
from job_finder.common.yamlio import load_model

#: File name of the manifest inside an eval-set directory.
MANIFEST_NAME = "manifest.yaml"
#: Sub-directory that holds the raw posting files.
RAW_DIR = "raw"
#: Suffixes a raw posting file may have.
RAW_SUFFIXES = (".html", ".txt")
#: ``source`` value of every posting in a synthetic set, and only there.
SYNTHETIC_SOURCE = "synthetic"


class EvalsetKind(StrEnum):
    """Which of the two eval sets a directory is configured as."""

    #: The committed fictional postings, checked in CI.
    SYNTHETIC = "synthetic"
    #: The user's real postings, kept local.
    REAL = "real"

    @property
    def is_synthetic(self) -> bool:
        """True for the set whose manifest must say ``synthetic: true``."""
        return self is EvalsetKind.SYNTHETIC


class Split(StrEnum):
    """Which part of an eval set a posting belongs to."""

    DEV = "dev"
    #: Never used for few-shot examples or prompt tuning.
    HELDOUT = "heldout"


#: Tags from the collection checklist in docs/evalset_guide.md. Other tags are
#: allowed; these are the ones a finished set should cover.
CHECKLIST_TAGS: tuple[str, ...] = (
    "mode-onsite",
    "mode-hybrid",
    "mode-remote-eu",
    "mode-remote-country",
    "salary-monthly-gross",
    "salary-b2b-rate",
    "salary-yearly",
    "salary-none",
    "lang-level",
    "seniority-junior",
    "seniority-mid",
    "seniority-senior",
    "mixed-language",
    "boilerplate-heavy",
)

#: ``<language>-<3 digits>``, e.g. ``pl-007``.
PostingId = Annotated[
    str, StringConstraints(pattern=rf"^({'|'.join(Lang)})-\d{{3}}$")
]


class Targets(FrozenModel):
    """How many postings a complete set has, per language."""

    per_language: int = Field(ge=1)
    heldout_per_language: int = Field(ge=0)

    @model_validator(mode="after")
    def _heldout_fits(self) -> Self:
        if self.heldout_per_language > self.per_language:
            raise ValueError("heldout_per_language cannot exceed per_language")
        return self


class PostingEntry(FrozenModel):
    """One posting of an eval set."""

    #: Stable id, ``<language>-<3 digits>``. Never reused, even after removal.
    id: PostingId
    #: The posting's main language, set by a human.
    language: Lang
    #: Where it came from, e.g. ``greenhouse``, ``pracuj.pl``, ``synthetic``.
    source: NonEmpty
    url: str | None = None
    captured_at: date
    #: Path relative to the set directory: ``raw/<id>.html`` or ``raw/<id>.txt``.
    raw_file: str
    sha256: Sha256
    split: Split
    tags: tuple[Slug, ...] = ()
    #: Id of the same job posted in another language, if any.
    variant_of: PostingId | None = None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if not self.id.startswith(f"{self.language}-"):
            raise ValueError(
                f"id {self.id!r} must start with its language {self.language!r}"
            )
        raw = PurePosixPath(self.raw_file)
        if raw.parent != PurePosixPath(RAW_DIR) or raw.stem != self.id or (
            raw.suffix not in RAW_SUFFIXES
        ):
            raise ValueError(
                f"raw_file {self.raw_file!r} must be {RAW_DIR}/{self.id} with "
                f"one of {', '.join(RAW_SUFFIXES)}"
            )
        check_unique(self.tags, "tag")
        if self.variant_of == self.id:
            raise ValueError(f"{self.id}: variant_of points at itself")
        return self


class Manifest(FrozenModel):
    """The whole ``manifest.yaml`` of one eval set."""

    #: Manifest format version.
    version: Literal[1]
    name: NonEmpty
    #: True for fictional postings. Synthetic and real postings never mix.
    synthetic: bool
    #: Set when collection is finished; then ``targets`` must be met.
    complete: bool = False
    targets: Targets
    postings: tuple[PostingEntry, ...] = ()

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        check_unique((posting.id for posting in self.postings), "posting id")
        by_id = {posting.id: posting for posting in self.postings}
        for posting in self.postings:
            _check_source(posting, synthetic=self.synthetic)
            if posting.variant_of is not None:
                _check_variant(posting, by_id.get(posting.variant_of))
        return self

    def content_hash(self) -> str:
        """Return the eval-set version: a hash of the manifest's content.

        The manifest pins every raw file by sha256, so once the set passes
        :func:`job_finder.evalset.check.check_evalset`, this hash covers the
        raw files too. YAML formatting, comments, key order and fields left
        at their default don't count.
        """
        return model_hash(self)


def _check_source(posting: PostingEntry, *, synthetic: bool) -> None:
    if synthetic:
        if posting.source != SYNTHETIC_SOURCE or posting.url is not None:
            raise ValueError(
                f"{posting.id}: postings of a synthetic set have source "
                f"{SYNTHETIC_SOURCE!r} and no url"
            )
    elif posting.source == SYNTHETIC_SOURCE or not posting.url:
        raise ValueError(
            f"{posting.id}: real postings need a url and a source other than "
            f"{SYNTHETIC_SOURCE!r}"
        )


def _check_variant(posting: PostingEntry, other: PostingEntry | None) -> None:
    if other is None:
        raise ValueError(f"{posting.id}: variant_of {posting.variant_of} not found")
    if other.language == posting.language:
        raise ValueError(f"{posting.id}: variant {other.id} has the same language")
    if other.split != posting.split:
        # A pair split across dev and heldout leaks the held-out job.
        raise ValueError(
            f"{posting.id}: variant {other.id} is in split {other.split!r}; "
            "both postings of a pair must be in the same split"
        )


def manifest_path(directory: Path) -> Path:
    """Return the manifest path of an eval-set directory."""
    return directory / MANIFEST_NAME


def load_manifest(directory: Path) -> Manifest:
    """Read and validate the manifest of an eval set.

    Args:
        directory: The eval-set directory.

    Returns:
        The validated manifest.

    Raises:
        FileNotFoundError: The manifest doesn't exist; the message says how to
            create one.
        UnreadableFileError: The file isn't UTF-8 text or can't be read.
        yaml.YAMLError: The file isn't valid YAML.
        pydantic.ValidationError: The content doesn't match the format.
    """
    return load_model(
        manifest_path(directory),
        Manifest,
        what="eval-set manifest",
        hint="run `make init` for the local real set, see docs/evalset_guide.md",
    )


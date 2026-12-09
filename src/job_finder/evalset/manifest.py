"""job_finder/evalset/manifest.py — The eval-set manifest format and its loader.

An eval set is a directory that holds ``manifest.yaml`` and the posting texts
in ``raw/``::

    <set>/
      manifest.yaml
      raw/pl-001.txt
      raw/en-002.html

The manifest lists every posting with its language, source, split and the
sha256 of its raw file. The committed synthetic set and the local real set use
the same format. The models here check everything that can be checked without
reading the raw files: id format, unique ids, variant pairs, and that synthetic
and real postings don't mix. :mod:`job_finder.evalset.main` checks the files.
"""

from datetime import date
from pathlib import Path, PurePosixPath
from typing import Annotated, Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

#: File name of the manifest inside an eval-set directory.
MANIFEST_NAME = "manifest.yaml"
#: Sub-directory that holds the raw posting files.
RAW_DIR = "raw"
#: Suffixes a raw posting file may have.
RAW_SUFFIXES = (".html", ".txt")
#: ``source`` value of every posting in a synthetic set, and only there.
SYNTHETIC_SOURCE = "synthetic"

#: Languages in scope. The label is the posting's main language, set by a human.
Language = Literal["pl", "en", "de"]
LANGUAGES: tuple[Language, ...] = ("pl", "en", "de")
#: ``heldout`` postings are never used for few-shot examples or prompt tuning.
Split = Literal["dev", "heldout"]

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

PostingId = Annotated[str, StringConstraints(pattern=r"^(pl|en|de)-\d{3}$")]
Tag = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")]
Sha256 = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class Targets(BaseModel):
    """How many postings a complete set has, per language."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    per_language: int = Field(ge=1)
    heldout_per_language: int = Field(ge=0)

    @model_validator(mode="after")
    def _heldout_fits(self) -> Self:
        if self.heldout_per_language > self.per_language:
            raise ValueError("heldout_per_language cannot exceed per_language")
        return self


class PostingEntry(BaseModel):
    """One posting of an eval set."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    #: Stable id, ``<language>-<3 digits>``. Never reused, even after removal.
    id: PostingId
    language: Language
    #: Where it came from, e.g. ``greenhouse``, ``pracuj.pl``, ``synthetic``.
    source: str = Field(min_length=1)
    url: str | None = None
    captured_at: date
    #: Path relative to the set directory: ``raw/<id>.html`` or ``raw/<id>.txt``.
    raw_file: str
    sha256: Sha256
    split: Split
    tags: tuple[Tag, ...] = ()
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
        if len(set(self.tags)) != len(self.tags):
            raise ValueError(f"{self.id}: duplicate tags")
        if self.variant_of == self.id:
            raise ValueError(f"{self.id}: variant_of points at itself")
        return self


class Manifest(BaseModel):
    """The whole ``manifest.yaml`` of one eval set."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    #: Manifest format version.
    version: Literal[1]
    name: str = Field(min_length=1)
    #: True for fictional postings. Synthetic and real postings never mix.
    synthetic: bool
    #: Set when collection is finished; then ``targets`` must be met.
    complete: bool = False
    targets: Targets
    postings: tuple[PostingEntry, ...] = ()

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        by_id: dict[str, PostingEntry] = {}
        for posting in self.postings:
            if posting.id in by_id:
                raise ValueError(f"duplicate posting id {posting.id}")
            by_id[posting.id] = posting
        for posting in self.postings:
            _check_source(posting, synthetic=self.synthetic)
            if posting.variant_of is not None:
                _check_variant(posting, by_id.get(posting.variant_of))
        return self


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
        yaml.YAMLError: The file isn't valid YAML.
        pydantic.ValidationError: The content doesn't match the format.
    """
    path = manifest_path(directory)
    if not path.is_file():
        raise FileNotFoundError(
            f"eval-set manifest not found at {path}; run `make init` for the "
            "local real set, see docs/evalset_guide.md"
        )
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return Manifest.model_validate(data)


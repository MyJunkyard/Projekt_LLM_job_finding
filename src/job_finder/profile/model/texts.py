"""job_finder/profile/model/texts.py — Profile texts in several languages.

Every role and item, and the profile header, has its wording in English, the
source, and optionally in Polish and German, as translations. A translation
has a review :class:`TextStatus` and records the hash of the English text it
was made from (``source_hash``); when the English text changes, the hashes
differ and the translation is stale.

:class:`Texts` holds one entity's texts by language and owns these rules;
:class:`BasicsText`, :class:`RoleText` and :class:`ItemText` are the content
of each kind of entity.
"""

from collections.abc import Iterator
from enum import StrEnum
from typing import ClassVar, Self

from pydantic import ConfigDict, RootModel, field_validator

from job_finder.common.hashing import model_hash
from job_finder.common.models import FrozenModel
from job_finder.common.types import Lang, NonEmpty, Sha256


class TextStatus(StrEnum):
    """Where a text stands: the English source, or a translation's review."""

    #: The English text; every translation is made from it.
    SOURCE = "source"
    #: A translation not reviewed yet (e.g. machine-made); not used in documents.
    DRAFT = "draft"
    #: A translation checked by the user; used in documents.
    REVIEWED = "reviewed"


class Text(FrozenModel):
    """Review fields every text has; subclasses add the content fields."""

    status: TextStatus = TextStatus.SOURCE
    #: Hash of the English text a translation was made from; unset on the
    #: source, and on a translation until it is imported.
    source_hash: Sha256 | None = None

    #: Fields that describe the review, not the content.
    REVIEW_FIELDS: ClassVar[frozenset[str]] = frozenset({"status", "source_hash"})

    def content_hash(self) -> str:
        """Return the hash of the content fields.

        Review fields and content fields left unset don't count.
        """
        return model_hash(self, exclude=self.REVIEW_FIELDS)


class BasicsText(Text):
    """Headline and summary of the profile header."""

    headline: str | None = None
    summary: str | None = None


class RoleText(Text):
    """Job title or degree, and an optional summary."""

    title: NonEmpty
    summary: str | None = None


class ItemText(Text):
    """Title and text of an item; which of them it needs depends on its kind."""

    title: NonEmpty | None = None
    text: NonEmpty | None = None


class Texts[T: Text](RootModel[dict[Lang, T]]):
    """One entity's texts by language, in the order en, pl, de.

    Rules: if there are texts, the English one is among them; it has status
    ``source`` and no ``source_hash``; every other text is a translation with
    status ``draft`` or ``reviewed``.
    """

    model_config = ConfigDict(frozen=True)

    #: The language every translation is made from.
    SOURCE: ClassVar[Lang] = Lang.EN

    @field_validator("root")
    @classmethod
    def _source_and_translations(cls, texts: dict[Lang, T]) -> dict[Lang, T]:
        if texts and cls.SOURCE not in texts:
            raise ValueError(f"texts need an {cls.SOURCE.value!r} text, the source")
        for lang, text in texts.items():
            if lang == cls.SOURCE:
                if text.status != TextStatus.SOURCE or text.source_hash is not None:
                    raise ValueError(
                        f"the {lang} text is the source; it has no status or "
                        "source_hash"
                    )
            elif text.status == TextStatus.SOURCE:
                raise ValueError(f"the {lang} text needs a status: draft or reviewed")
        return {lang: texts[lang] for lang in Lang if lang in texts}

    def __len__(self) -> int:
        """Return the number of languages."""
        return len(self.root)

    def __iter__(self) -> Iterator[Lang]:  # type: ignore[override]
        """Iterate over the languages, en first."""
        return iter(self.root)

    def __getitem__(self, lang: Lang) -> T:
        """Return the text in ``lang``.

        Raises:
            KeyError: If there is no text in ``lang``.
        """
        return self.root[lang]

    def items(self) -> Iterator[tuple[Lang, T]]:
        """Yield ``(language, text)`` pairs, en first."""
        yield from self.root.items()

    @property
    def source(self) -> T | None:
        """The English text, or ``None`` if there are no texts."""
        return self.root.get(self.SOURCE)

    def stale(self) -> tuple[Lang, ...]:
        """Return the languages whose translation was made from another EN text.

        A translation without a ``source_hash`` (not imported yet) is not
        stale: import records the current EN text for it.
        """
        source = self.source
        if source is None:
            return ()
        current = source.content_hash()
        return tuple(
            lang for lang, text in self.items()
            if lang != self.SOURCE and text.source_hash not in (None, current)
        )

    def with_source_hashes(self) -> Self:
        """Return the texts with the current EN hash on every unhashed translation."""
        source = self.source
        if source is None:
            return self
        current = source.content_hash()
        return type(self)({
            lang: text if lang == self.SOURCE or text.source_hash is not None
            else text.model_copy(update={"source_hash": current})
            for lang, text in self.items()
        })

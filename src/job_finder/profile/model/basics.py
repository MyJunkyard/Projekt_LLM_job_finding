"""job_finder/profile/model/basics.py — The profile header and spoken languages.

:class:`Basics` is the CV header: name, contact data, links, and the headline
and summary texts. :class:`SpokenLanguage` is one language the user speaks,
with a :class:`CefrLevel` and optionally the certificate item that backs it.
"""

from enum import StrEnum
from typing import Annotated, Self

from pydantic import Field, StringConstraints, model_validator

from job_finder.common.models import FrozenModel, check_unique
from job_finder.common.types import NonEmpty
from job_finder.profile.ids import ItemId
from job_finder.profile.model.texts import BasicsText, Texts

#: ISO 3166-1 alpha-2 country codes, e.g. ``PL``.
COUNTRY_CODE_PATTERN = r"^[A-Z]{2}$"
#: ISO 639-1 language codes, e.g. ``de``.
LANGUAGE_CODE_PATTERN = r"^[a-z]{2}$"

class Link(FrozenModel):
    """A link shown in the header: GitHub, LinkedIn, a portfolio."""

    network: NonEmpty
    url: NonEmpty


class Basics(FrozenModel):
    """Name, contact data, links, and the headline and summary texts."""

    full_name: NonEmpty
    email: str | None = None
    phone: str | None = None
    address: str | None = None
    city: str | None = None
    country_code: Annotated[
        str, StringConstraints(pattern=COUNTRY_CODE_PATTERN)
    ] | None = None
    links: tuple[Link, ...] = ()
    texts: Texts[BasicsText] = Field(default_factory=lambda: Texts[BasicsText]({}))

    @model_validator(mode="after")
    def _unique_networks(self) -> Self:
        check_unique((link.network for link in self.links), "link network")
        return self


class CefrLevel(StrEnum):
    """A CEFR level, or native."""

    A1 = "A1"
    A2 = "A2"
    B1 = "B1"
    B2 = "B2"
    C1 = "C1"
    C2 = "C2"
    NATIVE = "native"


class SpokenLanguage(FrozenModel):
    """A language the user speaks and their level in it."""

    #: Any language, not only the ones in scope.
    code: Annotated[str, StringConstraints(pattern=LANGUAGE_CODE_PATTERN)]
    level: CefrLevel
    #: Detail the level can't hold, e.g. "fluent speaking, basic writing".
    note: str | None = None
    #: The certificate item that backs the level.
    certificate: ItemId | None = None

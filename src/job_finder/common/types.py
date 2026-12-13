"""job_finder/common/types.py — Value types shared by every feature.

The languages the project works in, and the string formats that more than one
feature validates (content hashes, lowercase slugs). A feature-specific value
set belongs with its feature's models, not here.
"""

from enum import StrEnum
from typing import Annotated

from pydantic import StringConstraints


class Lang(StrEnum):
    """A language in scope, as an ISO 639-1 code.

    Postings, profile texts and generated documents are in one of these.
    Member order is the display order: English first.
    """

    EN = "en"
    PL = "pl"
    DE = "de"


#: Lowercase hex sha256.
SHA256_PATTERN = r"^[0-9a-f]{64}$"
Sha256 = Annotated[str, StringConstraints(pattern=SHA256_PATTERN)]

#: Lowercase words joined by single hyphens: ``mode-remote-eu``, ``fastapi``.
SLUG_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*$"
Slug = Annotated[str, StringConstraints(pattern=SLUG_PATTERN)]

#: A string with at least one character.
NonEmpty = Annotated[str, StringConstraints(min_length=1)]

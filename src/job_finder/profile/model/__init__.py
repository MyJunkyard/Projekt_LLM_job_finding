"""job_finder/profile/model — What a master profile is: pure, validated values.

The models here know nothing about files or the database. Each module owns
one part of the profile with its value sets and rules:

- :mod:`.dates`: year/month dates and periods;
- :mod:`.texts`: wording per language, translations and staleness;
- :mod:`.skills`: the skill vocabulary and its relations;
- :mod:`.experience`: roles and their items (the evidence);
- :mod:`.basics`: the header and spoken languages;
- :mod:`.master`: the whole profile and the rules that span it.

The meaning of each concept is in docs/profile_model.md.
"""

from job_finder.profile.model.basics import Basics, CefrLevel, Link, SpokenLanguage
from job_finder.profile.model.dates import PartialDate, Period, Precision, YearMonth
from job_finder.profile.model.experience import Item, ItemKind, Role, RoleKind, Weight
from job_finder.profile.model.master import MasterProfile, StaleText
from job_finder.profile.model.skills import (
    Label,
    Origin,
    Ref,
    Relation,
    RelationType,
    Skill,
    SkillKind,
    SkillVocabulary,
    Vocabulary,
)
from job_finder.profile.model.texts import (
    BasicsText,
    ItemText,
    RoleText,
    Text,
    Texts,
    TextStatus,
)

__all__ = [
    "Basics",
    "BasicsText",
    "CefrLevel",
    "Item",
    "ItemKind",
    "ItemText",
    "Label",
    "Link",
    "MasterProfile",
    "Origin",
    "PartialDate",
    "Period",
    "Precision",
    "Ref",
    "Relation",
    "RelationType",
    "Role",
    "RoleKind",
    "RoleText",
    "Skill",
    "SkillKind",
    "SkillVocabulary",
    "SpokenLanguage",
    "StaleText",
    "Text",
    "TextStatus",
    "Texts",
    "Vocabulary",
    "Weight",
    "YearMonth",
]

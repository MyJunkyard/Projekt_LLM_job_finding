"""job_finder/schema.py — Every table of the application, on one metadata.

Each feature keeps its tables next to its code (``profile/tables.py``).
Importing this module registers all of them on :data:`metadata`, which
Alembic autogenerate compares with the database and the tests create from.
Add each new feature's tables module to :data:`TABLE_MODULES`.
"""

from types import ModuleType

from sqlalchemy import MetaData

from job_finder.db.base import Base
from job_finder.profile import tables as profile_tables

#: The modules that define tables; importing them registers the tables.
TABLE_MODULES: tuple[ModuleType, ...] = (profile_tables,)

#: The metadata holding every table.
metadata: MetaData = Base.metadata

"""job_finder/profile/importer.py — Import a profile file into the database; export it.

An import is read, plan, then apply, so the caller can show the plan and ask
before anything is written:

1. :func:`read_file` reads and validates the file before any database work.
2. :func:`plan_file_import` reads the stored state
   (:mod:`~job_finder.profile.repository`), gives new roles and items IDs
   after every ID the database has used (:mod:`~job_finder.profile.ids`),
   and plans the import (:mod:`~job_finder.profile.changes`).
3. :func:`apply_import` writes the plan in the caller's transaction; the
   caller commits.

:func:`export_file` writes the live profile to a file
(:mod:`~job_finder.profile.yaml_file`).
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from job_finder.profile import changes, repository, yaml_file
from job_finder.profile.changes import ImportPlan
from job_finder.profile.ids import IdAllocator


@dataclass(frozen=True)
class ProfileFile:
    """A profile file read and checked, not yet numbered against the database."""

    path: Path
    #: The file's content as parsed YAML.
    data: Any


def read_file(path: Path) -> ProfileFile:
    """Read a profile file and check it, before any database work.

    New entries are numbered after the file's own IDs for this check only;
    :func:`plan_file_import` numbers them again after the database's.

    Raises:
        FileNotFoundError: The file doesn't exist.
        UnreadableFileError: It isn't UTF-8 text or can't be read.
        yaml.YAMLError: It isn't valid YAML.
        pydantic.ValidationError: Its content breaks the format or a rule.
    """
    data = yaml_file.read_file(path)
    yaml_file.parse_profile(data)
    return ProfileFile(path=path, data=data)


def plan_file_import(session: Session, file: ProfileFile) -> ImportPlan:
    """Plan importing a file over what the database holds; nothing is written.

    Raises:
        job_finder.profile.changes.ProfileImportError: If the file uses a
            retired ID.
    """
    state = repository.load_state(session)
    ids = IdAllocator.after(state.known)
    profile = yaml_file.parse_profile(file.data, ids)
    return changes.plan_import(state.profile, profile, state.known, ids.assigned)


def apply_import(session: Session, plan: ImportPlan) -> None:
    """Write a planned import in the session's transaction; the caller commits."""
    repository.write_profile(session, plan.profile)


def export_file(session: Session, path: Path) -> Path | None:
    """Write the live profile to ``path``, keeping a differing old file as .bak.

    Returns:
        The backup's path, or ``None`` if no backup was needed.

    Raises:
        job_finder.profile.repository.EmptyProfileError: If nothing has been
            imported yet.
    """
    return yaml_file.write_profile(path, repository.read_profile(session))

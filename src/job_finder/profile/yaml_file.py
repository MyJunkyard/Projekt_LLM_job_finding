"""job_finder/profile/yaml_file.py — The YAML file the user edits the profile in.

The file is a :class:`~job_finder.profile.model.MasterProfile` written for
people. This module owns every difference between the two:

- ``version:`` at the top (:data:`FORMAT_VERSION`) and a comment header;
- ``start`` and ``end`` sit directly on a role or item (the model nests them
  in a :class:`~job_finder.profile.model.Period`);
- new roles and items may leave out ``id``; :func:`parse_profile` fills it
  from an :class:`~job_finder.profile.ids.IdAllocator`;
- shorthands: a label, a ref or a relation target written as a plain string
  has only its main value (source ``user``, no ref label), and relations are
  listed by type under ``broader``, ``related`` and ``alternative``;
- a text lists its content before its review fields.

:func:`dump_profile` writes the shortest form, which loads back into an equal
profile. The format is described in docs/profile_guide.md. Nothing here
touches the database.
"""

import copy
import shutil
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any, Literal

from job_finder.common.models import FrozenModel
from job_finder.common.yamlio import dump_yaml, read_yaml
from job_finder.profile.ids import IdAllocator
from job_finder.profile.model import MasterProfile, RelationType, Text

#: Version of the file format, written as ``version:`` at the top.
FORMAT_VERSION = 1
#: First lines of a written file.
HEADER = (
    "# Master profile. Edit, then load with:\n"
    "#   python -m job_finder profile import <this file>\n"
    "# Format: docs/profile_guide.md\n"
)
_MISSING_HINT = (
    "export the current profile with `python -m job_finder profile export PATH`, "
    "or see docs/profile_guide.md"
)
_PERIOD_KEYS = ("start", "end")


class _Envelope(FrozenModel):
    """The fields of the file that are not part of the profile."""

    version: Literal[1]


# --- Reading -----------------------------------------------------------------


def load_profile(path: Path, ids: IdAllocator | None = None) -> MasterProfile:
    """Read and validate a profile file.

    Args:
        path: The file.
        ids: Gives new roles and items their IDs; reserve the database's IDs
            in it first. ``None`` numbers them after the file's own IDs.

    Raises:
        FileNotFoundError: The file doesn't exist.
        UnreadableFileError: It isn't UTF-8 text or can't be read.
        yaml.YAMLError: It isn't valid YAML.
        pydantic.ValidationError: Its content breaks the format or a rule.
    """
    return parse_profile(read_file(path), ids)


def read_file(path: Path) -> Any:
    """Read a profile file's YAML without validating it.

    Raises:
        FileNotFoundError: The file doesn't exist; the message says how to
            get one.
        UnreadableFileError: It isn't UTF-8 text or can't be read.
        yaml.YAMLError: It isn't valid YAML.
    """
    return read_yaml(path, what="profile file", hint=_MISSING_HINT)


def parse_profile(data: Any, ids: IdAllocator | None = None) -> MasterProfile:
    """Validate the parsed content of a profile file.

    Args:
        data: The file's content, as ``yaml.safe_load`` returns it.
        ids: As in :func:`load_profile`.

    Raises:
        pydantic.ValidationError: The content breaks the format or a rule.
    """
    if not isinstance(data, dict):
        return MasterProfile.model_validate(data)
    data = copy.deepcopy(data)
    _Envelope.model_validate({"version": data.pop("version")} if "version" in data
                             else {})
    allocator = ids if ids is not None else IdAllocator()
    allocator.reserve(_file_ids(data))
    for role in _dicts(data.get("roles")):
        for item in _dicts(role.get("items")):
            _expand_entry(item, allocator.new_item_id)
        _expand_entry(role, allocator.new_role_id)
    for item in _dicts(data.get("items")):
        _expand_entry(item, allocator.new_item_id)
    for skill in _dicts(data.get("skills")):
        _expand_skill(skill)
    return MasterProfile.model_validate(data)


def _dicts(value: Any) -> Iterator[dict[str, Any]]:
    """Yield the mappings of a list; anything else is left to validation."""
    if isinstance(value, list):
        yield from (entry for entry in value if isinstance(entry, dict))


def _file_ids(data: dict[str, Any]) -> Iterator[str]:
    for role in _dicts(data.get("roles")):
        yield from _ids([role, *_dicts(role.get("items"))])
    yield from _ids(_dicts(data.get("items")))


def _ids(entries: Any) -> Iterator[str]:
    return (entry["id"] for entry in entries if isinstance(entry.get("id"), str))


def _expand_entry(entry: dict[str, Any], new_id: Callable[[], str]) -> None:
    """Give a role or item its ID if it has none, and nest start/end."""
    if entry.get("id") is None:
        entry["id"] = new_id()
    if any(key in entry for key in _PERIOD_KEYS):
        entry["period"] = {key: entry.pop(key) for key in _PERIOD_KEYS if key in entry}


def _long(value: Any, key: str) -> Any:
    """Turn a shorthand string into its mapping; leave anything else as is."""
    if isinstance(value, str):
        return {key: value}
    return dict(value) if isinstance(value, dict) else value


def _expand_skill(skill: dict[str, Any]) -> None:
    labels = skill.get("labels")
    if isinstance(labels, dict):
        skill["labels"] = {
            lang: [_long(entry, "label") for entry in entries]
            if isinstance(entries, list) else entries
            for lang, entries in labels.items()
        }
    refs = skill.get("refs")
    if isinstance(refs, dict):
        skill["refs"] = {source: _long(ref, "ref") for source, ref in refs.items()}
    relations = []
    for relation_type in RelationType:
        if relation_type.value not in skill:
            continue
        entries = skill.pop(relation_type.value)
        if not isinstance(entries, list):
            relations.append(entries)  # not a list: let validation report it
            continue
        for entry in entries:
            edge = _long(entry, "skill")
            relations.append(
                edge | {"type": relation_type.value} if isinstance(edge, dict) else edge
            )
    if relations:
        skill["relations"] = relations


# --- Writing -----------------------------------------------------------------


def dump_profile(profile: MasterProfile) -> str:
    """Return the file text of a profile, in its shortest form."""
    data = profile.model_dump(mode="json", exclude_none=True, exclude_defaults=True)
    if "texts" in data["basics"]:
        data["basics"]["texts"] = _texts(data["basics"]["texts"])
    data["roles"] = [
        _entry(role) | ({"items": [_entry(item) for item in role["items"]]}
                        if "items" in role else {})
        for role in data.get("roles", [])
    ]
    data["items"] = [_entry(item) for item in data.get("items", [])]
    data["skills"] = [_skill(skill) for skill in data.get("skills", [])]
    data = {key: value for key, value in data.items() if value != []}
    return dump_yaml({"version": FORMAT_VERSION} | data, header=HEADER)


def write_profile(path: Path, profile: MasterProfile) -> Path | None:
    """Write a profile file, keeping a differing old file as ``<name>.bak``.

    Returns:
        The backup's path, or ``None`` if no backup was needed.
    """
    content = dump_profile(profile)
    backup = None
    if path.is_file() and path.read_text(encoding="utf-8") != content:
        backup = path.with_name(path.name + ".bak")
        shutil.copyfile(path, backup)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")
    return backup


def _entry(entry: dict[str, Any]) -> dict[str, Any]:
    """Flatten a dumped role or item: period in place, texts content first."""
    flat: dict[str, Any] = {}
    for key, value in entry.items():
        if key == "period":
            flat |= value
        elif key == "texts":
            flat[key] = _texts(value)
        else:
            flat[key] = value
    return flat


def _texts(texts: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    review = Text.REVIEW_FIELDS
    return {
        lang: {key: value for key, value in text.items() if key not in review}
        | {key: text[key] for key in ("status", "source_hash") if key in text}
        for lang, text in texts.items()
    }


def _short(value: dict[str, Any], key: str) -> Any:
    """Write a mapping that holds only its main value as the plain string."""
    return value[key] if set(value) == {key} else value


def _skill(skill: dict[str, Any]) -> dict[str, Any]:
    if "labels" in skill:
        skill["labels"] = {
            lang: [_short(label, "label") for label in labels]
            for lang, labels in skill["labels"].items()
        }
    if "refs" in skill:
        skill["refs"] = {
            source: _short(ref, "ref") for source, ref in skill["refs"].items()
        }
    for edge in skill.pop("relations", []):
        relation_type = edge.pop("type")
        skill.setdefault(relation_type, []).append(_short(edge, "skill"))
    return skill

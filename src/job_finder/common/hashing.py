"""job_finder/common/hashing.py — Content hashes of files and data.

The single definition of how the project fingerprints content: eval-set raw
files, eval-set versions and the EN text a translation was made from. Change
the algorithm only together with every stored hash that depends on it.

A model's hash leaves out fields at their default, so adding an optional
field to a model keeps the hashes of existing data valid.
"""

import hashlib
import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from pydantic import BaseModel


def file_sha256(path: Path) -> str:
    """Return the hex sha256 of a file's bytes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def json_hash(data: Any) -> str:
    """Return the hex sha256 of ``data`` as canonical JSON.

    Canonical means sorted keys, compact separators and unescaped Unicode,
    so the hash depends on the content only, not on key order or layout.

    Args:
        data: JSON-compatible data; dump pydantic models with
            ``mode="json"`` first.
    """
    payload = json.dumps(data, sort_keys=True, ensure_ascii=False,
                         separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def model_hash(model: BaseModel, *, exclude: Iterable[str] = ()) -> str:
    """Return the hash of a pydantic model's content.

    Fields at their default value don't count, at any depth, so a field added
    later with a default doesn't change the hash of data that leaves it unset.

    Args:
        model: The model to hash.
        exclude: Top-level fields to leave out as well.
    """
    return json_hash(model.model_dump(mode="json", exclude_defaults=True,
                                      exclude=set(exclude)))

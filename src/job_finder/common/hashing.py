"""job_finder/common/hashing.py — Content hashes of files and data.

The single definition of how the project fingerprints content: eval-set raw
files, eval-set versions and the EN text a translation was made from. Change
the algorithm only together with every stored hash that depends on it.
"""

import hashlib
import json
from pathlib import Path
from typing import Any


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

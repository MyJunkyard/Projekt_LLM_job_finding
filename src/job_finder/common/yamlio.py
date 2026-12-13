"""job_finder/common/yamlio.py — Read and write the project's YAML files.

The only module that parses or emits YAML. Every YAML input (the config, the
eval-set manifests, the profile file) is read with :func:`load_model`, so they
fail the same way: a missing file raises ``FileNotFoundError`` with a hint
that names the fix, malformed YAML raises ``yaml.YAMLError``, and content that
breaks the model raises ``pydantic.ValidationError``. An empty file is read as
an empty mapping.
"""

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ValidationError

#: Line width of written YAML; longer strings are folded.
YAML_WIDTH = 88

#: The errors :func:`load_model` raises for a file that can't be used.
LOAD_ERRORS: tuple[type[Exception], ...] = (
    FileNotFoundError, yaml.YAMLError, ValidationError
)


def read_yaml(path: Path, *, what: str, hint: str) -> Any:
    """Parse a YAML file.

    Args:
        path: The file.
        what: What the file is, for the error message (``config file``).
        hint: How to create the file, for the error message.

    Returns:
        The parsed data; ``{}`` for an empty file.

    Raises:
        FileNotFoundError: If ``path`` is not a file.
        yaml.YAMLError: If the file is not valid YAML.
    """
    if not path.is_file():
        raise FileNotFoundError(f"{what} not found at {path}; {hint}")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return {} if data is None else data


def load_model[M: BaseModel](path: Path, model: type[M], *, what: str,
                             hint: str) -> M:
    """Parse a YAML file and validate it into ``model``.

    Raises:
        FileNotFoundError: If ``path`` is not a file.
        yaml.YAMLError: If the file is not valid YAML.
        pydantic.ValidationError: If the content doesn't match ``model``.
    """
    return model.model_validate(read_yaml(path, what=what, hint=hint))


def dump_yaml(data: Any, header: str = "") -> str:
    """Return ``data`` as block-style YAML, keys in their given order.

    Args:
        data: Plain data: dicts, lists, strings, numbers, booleans, ``None``.
            Dump pydantic models with ``mode="json"`` first.
        header: Comment lines put before the data, each ending in a newline.
    """
    return header + yaml.safe_dump(
        data, sort_keys=False, allow_unicode=True, width=YAML_WIDTH
    )

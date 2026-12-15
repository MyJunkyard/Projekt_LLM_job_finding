"""job_finder/common/yamlio.py — Read and write the project's YAML files.

The only module that parses or emits YAML. Every YAML input (the config, the
eval-set manifests, the profile file) is read through :func:`read_yaml`, so
they fail the same way, with one of :data:`LOAD_ERRORS`:

- a missing file raises ``FileNotFoundError`` with a hint that names the fix;
- a file that isn't UTF-8 text, or can't be read, raises
  :class:`UnreadableFileError`;
- malformed YAML raises ``yaml.YAMLError``, and so does a key repeated in one
  mapping, which plain YAML loaders silently resolve to the last value;
- content that breaks the model raises ``pydantic.ValidationError``.

An empty file is read as an empty mapping.
"""

from collections.abc import Hashable
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ValidationError
from yaml.constructor import ConstructorError
from yaml.nodes import MappingNode

#: Line width of written YAML; longer strings are folded.
YAML_WIDTH = 88

#: The YAML tag of a merge key (``<<: *anchor``), which may repeat.
_MERGE_TAG = "tag:yaml.org,2002:merge"


class UnreadableFileError(OSError):
    """A file exists but can't be read as UTF-8 text."""


#: The errors :func:`read_yaml` and :func:`load_model` raise for a file that
#: can't be used.
LOAD_ERRORS: tuple[type[Exception], ...] = (
    FileNotFoundError, UnreadableFileError, yaml.YAMLError, ValidationError
)


class _UniqueKeyLoader(yaml.SafeLoader):
    """The safe loader, except that a key repeated in one mapping is an error."""

    def construct_mapping(
        self, node: MappingNode, deep: bool = False
    ) -> dict[Hashable, Any]:
        seen: set[Hashable] = set()
        for key_node, _ in node.value:
            if key_node.tag == _MERGE_TAG:
                continue
            key = self.construct_object(key_node, deep=deep)
            if not isinstance(key, Hashable):
                continue  # the base class reports an unhashable key
            if key in seen:
                raise ConstructorError(
                    "while constructing a mapping", node.start_mark,
                    f"found duplicate key {key!r}", key_node.start_mark,
                )
            seen.add(key)
        return super().construct_mapping(node, deep=deep)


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
        UnreadableFileError: If the file isn't UTF-8 text or can't be read.
        yaml.YAMLError: If the file is not valid YAML, or repeats a key in one
            mapping.
    """
    if not path.is_file():
        raise FileNotFoundError(f"{what} not found at {path}; {hint}")
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as e:
        raise UnreadableFileError(
            f"{what} at {path} is not UTF-8 text (byte {e.start} can't be "
            "decoded); save it as UTF-8"
        ) from e
    except OSError as e:
        raise UnreadableFileError(f"cannot read {what} at {path}: {e}") from e
    data = yaml.load(text, Loader=_UniqueKeyLoader)
    return {} if data is None else data


def load_model[M: BaseModel](path: Path, model: type[M], *, what: str,
                             hint: str) -> M:
    """Parse a YAML file and validate it into ``model``.

    Raises:
        FileNotFoundError: If ``path`` is not a file.
        UnreadableFileError: If the file isn't UTF-8 text or can't be read.
        yaml.YAMLError: If the file is not valid YAML, or repeats a key.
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

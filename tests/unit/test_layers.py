"""Unit tests for the package layering — which module may import which.

Each module's ``import`` statements are read from its source (nothing is
imported). Every module of the package falls under one rule of
:data:`_ALLOWED`, found by the longest matching name prefix, which lists the
package modules it may import; :data:`_FORBIDDEN` lists outside libraries a
pure module must not touch. A new module either fits an existing rule or
needs a new one here, which makes the layering a decision, not an accident.

The rules (docs/local/structure_review_2026-12-13.md):

- ``common`` imports nothing of the package, except that ``logsetup``
  takes the logging config section; ``config`` imports only ``common``.
- ``db`` is infrastructure and imports no feature; its Alembic ``env.py``
  reaches the tables through ``job_finder.schema``.
- In ``profile``, the model is pure (``common`` and ``profile.ids`` only);
  the file format, the tables and the diff each build on the model; the
  repository builds on the tables; the importer ties them together.
- Only ``cli`` and ``__main__`` sit on top of everything.
"""

import ast
from pathlib import Path

import pytest

import job_finder

_PACKAGE_DIR = Path(job_finder.__file__).resolve().parent

_COMMON = ("job_finder.common",)
_MODEL = (*_COMMON, "job_finder.profile.ids", "job_finder.profile.model")

#: Module name prefix → the package modules it may import (by prefix).
_ALLOWED: dict[str, tuple[str, ...]] = {
    "job_finder": (),
    "job_finder.__main__": ("job_finder.cli",),
    "job_finder.cli": ("job_finder",),
    "job_finder.common": _COMMON,
    # Logging is set up from its config section; the one way up from common.
    "job_finder.common.logsetup": (*_COMMON, "job_finder.config.models"),
    "job_finder.config": (*_COMMON, "job_finder.config"),
    "job_finder.db": (*_COMMON, "job_finder.config", "job_finder.db"),
    "job_finder.db.migrations.env": ("job_finder.schema",),
    "job_finder.evalset": (*_COMMON, "job_finder.evalset"),
    "job_finder.schema": ("job_finder.db.base", "job_finder.profile.tables"),
    "job_finder.profile": (),
    "job_finder.profile.ids": _COMMON,
    "job_finder.profile.model": _MODEL,
    "job_finder.profile.yaml_file": _MODEL,
    "job_finder.profile.changes": _MODEL,
    "job_finder.profile.tables": (*_MODEL, "job_finder.db.base"),
    "job_finder.profile.repository": (*_MODEL, "job_finder.db.base",
                                      "job_finder.profile.tables"),
    "job_finder.profile.importer": (*_MODEL, "job_finder.profile.changes",
                                    "job_finder.profile.repository",
                                    "job_finder.profile.yaml_file"),
    "job_finder.profile.graph": (*_MODEL, "job_finder.db.base"),
}

_NO_STORAGE = ("sqlalchemy", "alembic", "psycopg", "yaml")

#: Module name prefix → outside libraries it must not import.
_FORBIDDEN: dict[str, tuple[str, ...]] = {
    "job_finder.profile.model": _NO_STORAGE,
    "job_finder.profile.ids": _NO_STORAGE,
    "job_finder.profile.changes": _NO_STORAGE,
    "job_finder.profile.yaml_file": ("sqlalchemy", "alembic", "psycopg"),
    "job_finder.profile.repository": ("yaml",),
    "job_finder.profile.tables": ("yaml",),
}


def _module_name(path: Path) -> str:
    parts = ["job_finder", *path.relative_to(_PACKAGE_DIR).with_suffix("").parts]
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _modules() -> dict[str, Path]:
    return {_module_name(path): path for path in sorted(_PACKAGE_DIR.rglob("*.py"))}


def _imports(name: str, path: Path, modules: dict[str, Path]) -> set[str]:
    """The absolute names imported by the module at ``path``.

    ``from a import b`` counts as importing ``a.b`` if that is a module of
    the package, else as importing ``a``.
    """
    package = name if path.name == "__init__.py" else name.rpartition(".")[0]
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                anchor = package.rsplit(".", node.level - 1)[0]
                base = f"{anchor}.{base}" if base else anchor
            for alias in node.names:
                submodule = f"{base}.{alias.name}"
                found.add(submodule if submodule in modules else base)
    return found


def _rule[T](name: str, rules: dict[str, T]) -> T | None:
    matches = [key for key in rules if name == key or name.startswith(key + ".")]
    return rules[max(matches, key=len)] if matches else None


def _within(name: str, prefixes: tuple[str, ...]) -> bool:
    return any(name == p or name.startswith(p + ".") for p in prefixes)


def _package_imports(name: str, path: Path, modules: dict[str, Path]) -> set[str]:
    """The package modules a module imports, ignoring names that are not modules."""
    return {
        imported for imported in _imports(name, path, modules)
        if imported in modules and imported != name
    }


_MODULES = _modules()


class TestLayers:
    """Pins which package modules and libraries each module may import."""

    def test_every_module_has_a_rule(self) -> None:
        """Negative: a module outside every rule fails until a rule is added."""
        assert {name for name in _MODULES if _rule(name, _ALLOWED) is None} == set()

    @pytest.mark.parametrize("name", sorted(_MODULES))
    def test_package_imports_follow_the_rules(self, name: str) -> None:
        """Positive: every package module imported is one the rule allows."""
        allowed = _rule(name, _ALLOWED)
        assert allowed is not None
        imported = _package_imports(name, _MODULES[name], _MODULES)
        assert {i for i in imported if not _within(i, allowed)} == set()

    @pytest.mark.parametrize("name", sorted(n for n in _MODULES
                                            if _rule(n, _FORBIDDEN)))
    def test_pure_modules_skip_storage_libraries(self, name: str) -> None:
        """Negative: the model and the diff import no database or YAML library."""
        forbidden = _rule(name, _FORBIDDEN)
        assert forbidden is not None
        imported = _imports(name, _MODULES[name], _MODULES)
        assert {i for i in imported if _within(i, forbidden)} == set()

    def test_the_reader_sees_imports(self) -> None:
        """Positive: absolute, from-module and relative forms are all read."""
        imported = _package_imports(
            "job_finder.profile.repository",
            _MODULES["job_finder.profile.repository"], _MODULES,
        )
        assert {"job_finder.profile.tables", "job_finder.db.base"} <= imported
        assert _rule("job_finder.profile.model.skills", _ALLOWED) == _MODEL

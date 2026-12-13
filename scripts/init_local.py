"""Create the local copies of committed templates, never overwriting existing ones.

Run from the repo root (``make init``). Each pair is (template, local copy).
It also creates the local directories in ``DIRS``.
"""

import shutil
import sys
from pathlib import Path

TEMPLATES: tuple[tuple[str, str], ...] = (
    ("params.example.yaml", "params.yaml"),
    ("secrets/.env.example", "secrets/.env"),
    ("evalsets/manifest.example.yaml", "data/evalsets/real/manifest.yaml"),
)
DIRS: tuple[str, ...] = ("data/evalsets/real/raw", "data/profile")


def main() -> int:
    for template, local in TEMPLATES:
        target = Path(local)
        if target.exists():
            print(f"kept existing {target}")
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(template, target)
        print(f"created {target} from {template}; fill in its local values")
    for directory in DIRS:
        Path(directory).mkdir(parents=True, exist_ok=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

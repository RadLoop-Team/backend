"""Reproduce or check the two sibling repositories used for integration."""

import argparse
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULES = ("frontend", "inference")


def revisions(root):
    pins = json.loads((root / "integration.lock.json").read_text(encoding="utf-8"))
    if (
        not isinstance(pins, dict)
        or set(pins) != set(MODULES)
        or not all(
            isinstance(value, str) and re.fullmatch("[0-9a-f]{40}", value)
            for value in pins.values()
        )
    ):
        raise ValueError("expected a full Git SHA for frontend and inference")
    return pins


def head(root):
    if root.is_symlink() or root.resolve() != root or not (root / ".git").exists():
        raise ValueError(f"expected an independent checkout at {root}")
    return subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=root, text=True
    ).strip()


def check(root, clone=False):
    for name, sha in revisions(root).items():
        path = root.parent / name
        if clone and not path.exists() and not path.is_symlink():
            url = f"https://github.com/RadLoop-Team/{name}.git"
            subprocess.run(["git", "clone", "--no-checkout", url, path], check=True)
            subprocess.run(["git", "checkout", "--detach", sha], cwd=path, check=True)
        if head(path) != sha:
            raise ValueError(f"{name} HEAD differs from {sha} at {path}")
        print(name, sha)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--clone", action="store_true", help="populate missing siblings only"
    )
    mode.add_argument("--update", choices=MODULES, help="record one sibling HEAD")
    args = parser.parse_args()
    if args.update:
        pins = revisions(ROOT)
        pins[args.update] = head(ROOT.parent / args.update)
        (ROOT / "integration.lock.json").write_text(
            json.dumps(pins, indent=2) + "\n", encoding="utf-8"
        )
    else:
        check(ROOT, args.clone)

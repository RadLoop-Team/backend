"""Make and test a non-Git copy, including new, untracked implementation files."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts import pins

ROOT = Path(__file__).resolve().parents[1]


def manifest():
    pins.check(ROOT)
    for repo in ("backend", *pins.MODULES):
        root = ROOT if repo == "backend" else ROOT.parent / repo
        prefix = Path(".") if repo == "backend" else Path(repo)
        yield from repository_files(root, prefix)


def repository_files(root, prefix):
    def files(*args):
        result = subprocess.check_output(["git", "ls-files", "-z", *args], cwd=root)
        return {prefix / os.fsdecode(x) for x in result.split(b"\0") if x}

    tracked = files("--cached")
    extra = files("--others", "--exclude-standard")
    public_envs = {
        Path("frontend/.env.development"),
        Path("frontend/.env.production"),
        Path("frontend/.env.example"),
    }
    new_sources = {
        ".github/workflows/radloop.yml",
        "alembic.ini",
        "requirements.txt",
        "requirements-dev.txt",
        "integration.lock.json",
        "pyproject.toml",
        ".gitattributes",
        "inference/pyproject.toml",
        "backend/migrations/script.py.mako",
        "docs/engineering-audit.md",
        "docs/team/03-preflight.md",
        "docs/phase3.md",
        "docs/phase5-behavior-evaluation.md",
        "docs/phase6-development.md",
        "dev.ps1",
        "compose.dev.yaml",
        "constraints-win-py311.txt",
        "docs/phase3-final-acceptance.md",
        "docs/phase3-final-results.json",
        "docs/phase3-final/defects.md",
        "docs/phase3-final/model.md",
        "docs/phase3-final/demo.md",
        "docs/phase3-final/cases.md",
        "docs/phase3-final/evidence.json",
        "docs/phase3-final/changes.md",
        "docs/phase3-evaluation/index.html",
        "docs/phase3-evaluation/cases.csv",
        "docs/phase3-evaluation/performance.csv",
        "docs/phase3-evaluation/worker.csv",
        "docs/phase3-evaluation/inputs.json",
        "docs/phase3-evaluation/expected.json",
        "docs/phase3-evaluation/criteria.json",
        "docs/phase3-evaluation/responses.jsonl",
        "inference/check.sh",
        "inference/README.md",
        "inference/requirements.txt",
        "inference/config.example.toml",
        "inference/examples/fixture.toml",
        "inference/examples/pairs.json",
        "inference/examples/batch.jsonl",
        "inference/examples/invalid/mixed.jsonl",
        "inference/examples/invalid/bad-quote.json",
        "frontend/playwright.real.config.ts",
        "scripts/check.sh",
    }

    def deliverable(path):
        name = path.as_posix()
        if name in new_sources:
            return True
        if path.suffix == ".py":
            return path.parts[0] in {"backend", "inference", "scripts"}
        if path.suffix in {".ts", ".tsx", ".css"}:
            return name.startswith(
                ("frontend/tests/", "frontend/src/", "frontend/scripts/")
            )
        if path.suffix == ".json":
            return name.startswith(
                (
                    "inference/schemas/",
                    "inference/examples/inputs/",
                    "inference/examples/responses/",
                )
            )
        return False

    for path in sorted(tracked | extra):
        if prefix == Path(".") and path.parts[0] in pins.MODULES:
            raise ValueError(f"unexpected nested repository {path}")
        if any(
            part.lower() in {"secrets", "private", "local", ".local", "__pycache__"}
            for part in path.parts
        ):
            continue
        if path not in tracked and not deliverable(path):
            # Never expand an allow-list silently. New fixtures and CI files
            # need an explicit review before they can travel with the source.
            if path.as_posix().startswith(
                (
                    ".github/workflows/",
                    "docs/",
                    "scripts/",
                    "backend/tests/",
                    "inference/tests/",
                    "frontend/tests/",
                )
            ) and path.suffix in {
                ".md",
                ".sh",
                ".csv",
                ".json",
                ".jsonl",
                ".yaml",
                ".yml",
                ".toml",
            }:
                print("unlisted source excluded ·", path, file=sys.stderr)
            continue
        if path.name.startswith(".env"):
            if path not in public_envs:
                continue
            if (
                path not in tracked
                or subprocess.run(
                    ["git", "diff", "--quiet", "HEAD", "--", path.name],
                    cwd=root,
                    check=False,
                ).returncode
            ):
                raise ValueError("local environment override is not distributable")
        source = root / path.relative_to(prefix)
        if (
            not source.is_file()
            or source.is_symlink()
            or not source.resolve().is_relative_to(root)
        ):
            raise ValueError("unexpected source file " + str(path))
        yield Path("backend") / path if prefix == Path(".") else path


def copy_sources(destination):
    count = 0
    for path in manifest():
        target = destination / path
        target.parent.mkdir(parents=True, exist_ok=True)
        source = (
            ROOT / Path(*path.parts[1:])
            if path.parts[0] == "backend"
            else ROOT.parent / path
        )
        shutil.copy2(source, target)
        count += 1
    print(f"clean copy · {count} files", flush=True)


def contents(root):
    return {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in root.rglob("*")
        if p.is_file()
    }


def verify(cwd, standalone):
    before = contents(cwd)
    python = Path(sys.executable)
    env = {
        "PATH": str(python.parent) + os.pathsep + os.environ["PATH"],
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONNOUSERSITE": "1",
        "PYTHONPATH": str(cwd),
        "PYTHONUTF8": "1",
        **({"SYSTEMROOT": os.environ["SYSTEMROOT"]} if os.name == "nt" else {}),
    }

    def run(*args, expected=0, output=False, backend=False):
        result = subprocess.run(
            args,
            cwd=cwd / "backend" if backend else cwd,
            env=env,
            check=False,
            stdout=subprocess.PIPE if output else None,
        )
        if result.returncode != expected:
            raise RuntimeError(f"unexpected exit {result.returncode} from {args[0]}")
        return result.stdout

    run(
        python,
        "-c",
        """from pathlib import Path
import os,sys
import inference.contract as module
assert Path(module.__file__).resolve() == Path.cwd()/"inference/contract.py"
assert not ({"sqlalchemy","fastapi","backend"} & set(sys.modules))
assert not any(k.startswith(("PG","RADLOOP_","DATABASE")) for k in os.environ)
print("standalone · loaded from copy · no database configuration")""",
    )
    # ZIP extractors can drop the executable bit even on POSIX.
    run("sh", "inference/check.sh")
    replay = run(python, "-m", "scripts.phase3_eval", output=True, backend=True)
    print("synthetic holdout replay", json.loads(replay.splitlines()[-1]), flush=True)
    run(python, "-m", "scripts.phase3_perf", backend=True)
    tests = [
        ("one", "inputs/schedule.json", 0, ["located"]),
        (
            "batch",
            "batch.jsonl",
            0,
            ["located", "located", "located", "located", "located", "not_mentioned"],
        ),
        (
            "batch",
            "invalid/mixed.jsonl",
            1,
            ["located", "UNSUPPORTED_VERSION", "located"],
        ),
        ("one", "inputs/evaluation.json", 1, ["NOT_CONFIGURED"]),
    ]
    for mode, name, code, expected in tests:
        args = (
            []
            if expected == ["NOT_CONFIGURED"]
            else ["--config", "inference/examples/fixture.toml"]
        )
        raw = run(
            python,
            "-m",
            "inference",
            mode,
            "inference/examples/" + name,
            *args,
            expected=code,
            output=True,
        )
        rows = [json.loads(line) for line in raw.splitlines()]
        actual = [row.get("status") or row["error"] for row in rows]
        assert actual == expected, (name, actual)
        assert all(row["line"] == i for i, row in enumerate(rows, 1))
        print(name, actual, "exit", code, flush=True)
    if not standalone:
        run(
            python,
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            "backend/tests/test_handoff.py",
            backend=True,
        )
    after = contents(cwd)
    if before != after:
        changed = sorted(
            k for k in before.keys() | after.keys() if before.get(k) != after.get(k)
        )
        raise RuntimeError("verification changed the copy: " + ", ".join(changed[:4]))
    print("handoff · unchanged sources · no generated cache", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--standalone",
        action="store_true",
        help="exercise inference only, no business services",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--verify-copy",
        action="store_true",
        help="verify this already extracted source package without using Git",
    )
    mode.add_argument(
        "--destination",
        type=Path,
        help="optionally retain the tested files in a NEW directory outside the worktree",
    )
    args = parser.parse_args()
    if args.verify_copy:
        if (ROOT / ".git").exists():
            parser.error("in a Git worktree run scripts.handoff without --verify-copy")
        verify(ROOT.parent, args.standalone)
        return
    with TemporaryDirectory(prefix="radloop-handoff-") as scratch:
        path = Path(scratch)
        if args.destination:
            path = args.destination.resolve()
            if any(
                path.is_relative_to(repo)
                for repo in (ROOT, ROOT.parent / "frontend", ROOT.parent / "inference")
            ):
                parser.error("destination must be outside the worktree")
            path.mkdir(mode=0o700, exist_ok=False)
        copy_sources(path)
        verify(path, args.standalone)


if __name__ == "__main__":
    main()

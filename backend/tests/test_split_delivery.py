"""Exercise a clean integration checkout without credentials or network access."""

import json
import subprocess
from pathlib import Path

import pytest

from scripts import handoff, pins


def git(path, *args):
    return subprocess.check_output(
        [
            "git",
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=test@example.invalid",
            "-c",
            "commit.gpgSign=false",
            *args,
        ],
        cwd=path,
        text=True,
    ).strip()


def test_package_includes_pinned_siblings(tmp_path, monkeypatch):
    root = tmp_path / "backend"
    root.mkdir()
    monkeypatch.setattr(handoff, "ROOT", root)
    git(root, "init", "-q")
    revisions = {}
    for name in ("frontend", "inference"):
        module = tmp_path / name
        module.mkdir()
        git(module, "init", "-q")
        (module / "README.md").write_text(name)
        if name == "frontend":
            (module / ".env.production").write_text("VITE_ENABLE_MOCK=false")
        git(module, "add", ".")
        git(module, "commit", "-qm", "fixture")
        revisions[name] = git(module, "rev-parse", "HEAD")
    lock = root / "integration.lock.json"
    lock.write_text(json.dumps(revisions))
    pins.check(root)
    (tmp_path / "frontend/.env.local").write_text("local")
    assert set(handoff.manifest()) == {
        Path("backend/integration.lock.json"),
        Path("frontend/README.md"),
        Path("inference/README.md"),
        Path("frontend/.env.production"),
    }
    (tmp_path / "frontend/.env.production").write_text("override")
    with pytest.raises(ValueError, match="environment override"):
        list(handoff.manifest())
    git(tmp_path / "inference", "commit", "--allow-empty", "-qm", "unapproved")
    with pytest.raises(ValueError, match="HEAD differs"):
        list(handoff.manifest())
    (tmp_path / "frontend").rename(tmp_path / "uninitialized")
    with pytest.raises(ValueError, match="independent checkout"):
        list(handoff.manifest())
    lock.write_text(json.dumps({**revisions, "frontend": "main"}))
    with pytest.raises(ValueError, match="full Git SHA"):
        pins.check(root)


def test_clone_uses_locked_revision_and_preserves_existing_work(tmp_path, monkeypatch):
    root = tmp_path / "backend"
    root.mkdir()
    origin = tmp_path / "origin"
    origin.mkdir()
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", f"url.{origin.as_uri()}/.insteadOf")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "https://github.com/RadLoop-Team/")
    revisions = {}
    for name in pins.MODULES:
        repo = origin / f"{name}.git"
        repo.mkdir()
        git(repo, "init", "-q")
        git(repo, "commit", "--allow-empty", "-qm", "locked")
        revisions[name] = git(repo, "rev-parse", "HEAD")
        git(repo, "commit", "--allow-empty", "-qm", "latest")
    (root / "integration.lock.json").write_text(json.dumps(revisions))
    pins.check(root, clone=True)
    frontend = tmp_path / "frontend"
    git(frontend, "switch", "-qc", "work")
    git(frontend, "commit", "--allow-empty", "-qm", "local")
    with pytest.raises(ValueError, match="HEAD differs"):
        pins.check(root, clone=True)
    assert git(frontend, "branch", "--show-current") == "work"

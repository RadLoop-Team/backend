"""Exercise a clean integration checkout without credentials or network access."""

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


def test_package_includes_pinned_private_sources(tmp_path, monkeypatch):
    monkeypatch.setattr(handoff, "ROOT", tmp_path)
    monkeypatch.setattr(pins, "ROOT", tmp_path)
    git(tmp_path, "init", "-q")
    workflow = ""
    for name in ("frontend", "inference"):
        module = tmp_path / name
        module.mkdir()
        git(module, "init", "-q")
        (module / "README.md").write_text(name)
        if name == "frontend":
            (module / ".env.production").write_text("VITE_ENABLE_MOCK=false")
        git(module, "add", ".")
        git(module, "commit", "-qm", "fixture")
        sha = git(module, "rev-parse", "HEAD")
        git(tmp_path, "update-index", "--add", "--cacheinfo", f"160000,{sha},{name}")
        workflow += (
            f"- uses: RadLoop-Team/{name}/.github/actions/source@" + "0" * 40 + "\n"
        )
    synced = pins.sync(workflow)
    assert synced != workflow and pins.sync(synced) == synced
    (tmp_path / "frontend/.env.local").write_text("local")
    assert set(handoff.manifest()) == {
        Path("frontend/README.md"),
        Path("inference/README.md"),
        Path("frontend/.env.production"),
    }
    (tmp_path / "frontend/.env.production").write_text("override")
    with pytest.raises(ValueError, match="environment override"):
        list(handoff.manifest())
    git(tmp_path / "inference", "commit", "--allow-empty", "-qm", "unapproved")
    with pytest.raises(ValueError, match="unstaged revision"):
        list(handoff.manifest())
    (tmp_path / "frontend").rename(tmp_path / "uninitialized")
    with pytest.raises(ValueError, match="initialize frontend"):
        list(handoff.manifest())

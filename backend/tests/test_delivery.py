"""Exercise handoff rules without the caller's Git index or personal files."""

import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from scripts import handoff, verify_acceptance


def test_untracked_sources_and_private_files(tmp_path, monkeypatch, capsys):
    public = {
        "compose.dev.yaml",
        "dev.ps1",
        "constraints-win-py311.txt",
        "docs/phase6-development.md",
        "scripts/check.sh",
        ".github/workflows/radloop.yml",
        "docs/engineering-audit.md",
        "backend/migrations/versions/0009_inference_observations.py",
        "frontend/tests/real/booking.spec.ts",
        "inference/schemas/input-1.1.json",
    }
    other = {
        "scripts/.local/debug.py",
        "backend/private/note.py",
        "frontend/.env.local",
        "scripts/local/debug.py",
        "docs/personal.txt",
        "frontend/tests/unknown.json",
    }
    for name in public | other:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("synthetic")
    selected = set()
    for prefix in (Path("."), Path("frontend"), Path("inference")):
        items = []
        for path in map(Path, public | other):
            repo = path.parts[0] if path.parts[0] in {"frontend", "inference"} else "."
            if prefix == Path(repo):
                items.append(path.relative_to(prefix).as_posix().encode())
        extra = b"\0".join(items)
        monkeypatch.setattr(
            handoff.subprocess, "check_output", Mock(side_effect=[b"", extra])
        )
        selected.update(
            p.as_posix() for p in handoff.repository_files(tmp_path / prefix, prefix)
        )
    assert selected == {
        name if name.startswith(("frontend/", "inference/")) else "backend/" + name
        for name in public
    }
    assert "unknown.json" in capsys.readouterr().err


def test_handoff_rejects_local_override_and_symlink(tmp_path, monkeypatch):
    source = tmp_path / "scripts/invalid.py"
    source.parent.mkdir()
    target = tmp_path / "private.txt"
    target.touch()
    try:
        source.symlink_to(target)
    except OSError as exc:
        if getattr(exc, "winerror", None) != 1314:
            raise
        # Windows without Developer Mode requires a privilege to create links.
        source.touch()
        monkeypatch.setattr(Path, "is_symlink", lambda path: path == source)
    answers = [b".env.production", b"", b"", b"scripts/invalid.py"]
    monkeypatch.setattr(handoff.subprocess, "check_output", Mock(side_effect=answers))
    monkeypatch.setattr(
        handoff.subprocess, "run", Mock(return_value=Mock(returncode=1))
    )
    with pytest.raises(ValueError, match="environment override"):
        list(handoff.repository_files(tmp_path, Path("frontend")))
    with pytest.raises(ValueError, match="unexpected source"):
        list(handoff.repository_files(tmp_path, Path(".")))


def test_frozen_failures_cannot_silently_become_passes():
    report = Path(__file__).resolve().parents[2] / "docs/phase3-final-results.json"
    record = json.loads(report.read_text(encoding="utf-8"))
    verify_acceptance.verify_checklist(record)
    record["cases"]["A04"]["status"] = "通过"
    with pytest.raises(ValueError, match="A04"):
        verify_acceptance.verify_checklist(record)

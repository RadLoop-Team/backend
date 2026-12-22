"""Keep private Actions checkouts in sync with the two staged Git links."""

import argparse
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/radloop.yml"


def sync(text):
    for name in ("frontend", "inference"):
        entry = subprocess.check_output(
            ["git", "ls-files", "--stage", "--", name], cwd=ROOT, text=True
        )
        match = re.fullmatch(r"160000 ([0-9a-f]{40}) 0\t" + name + r"\n", entry)
        if not match:
            raise ValueError(f"missing staged Git link for {name}")
        sha = match.group(1)
        action = f"uses: RadLoop-Team/{name}/.github/actions/source@"
        pattern = r"(?m)^( *- " + re.escape(action) + r")[0-9a-f]{40}$"
        text, n = re.subn(pattern, r"\g<1>" + sha, text)
        if n != 1:
            raise ValueError(f"expected a single pinned checkout for {name}")
        print(f"{name} {sha}")
    return text


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--update", action="store_true")
    args = parser.parse_args()
    current = WORKFLOW.read_text(encoding="utf-8")
    expected = sync(current)
    if expected != current:
        if not args.update:
            parser.error(
                "pin mismatch: stage submodules and run python -m scripts.pins --update"
            )
        WORKFLOW.write_text(expected, encoding="utf-8")

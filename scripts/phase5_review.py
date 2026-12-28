"""Verify provenance and merge two independent votes without copying text."""

import hashlib
import json

from inference.evaluation.pairs import digest
from inference.evaluation.screen import metrics

PHASE4 = {
    "frozen/lock.json": "fe4e5dffc9261f5e6efeec611a941c0684f08d7b2d47d391811a9a2bc9699a87",
    "selection.json": "c8e0aba299f9f58b06676f6aa644f232ba247d0044ce9bc11a19025549aa012e",
    "results/validation.json": "c45a4960757938e7e5c40c3169a97624dba7f4f7c73962d1521da71b6dde4a42",
}


def verify_archive(directory):
    for name, expected in PHASE4.items():
        if hashlib.sha256((directory / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"第四阶段摘要不符 {name}")
    return {"verified": PHASE4, "leads": ["V44", "V04", "V26", "V67"]}


def template(run, archive=None):
    keys = [c["id"] for c in run["cases"] if c["status"] in ("passed", "mismatch")]
    if archive:
        keys.extend(archive["leads"])
    return {
        "batch": digest([run["sha256"], keys, archive]),
        "reviewer": "",
        "votes": dict.fromkeys(keys, ""),
    }


def merge_reviews(form, paths, run):
    records = []
    for path in paths:
        record = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(record, dict) or record.get("batch") != form["batch"]:
            raise ValueError("复核批次不匹配")
        reviewer = record.get("reviewer")
        votes = record.get("votes")
        if not isinstance(reviewer, str) or not reviewer.strip():
            raise ValueError("需要复核者代号")
        if (
            not isinstance(votes, dict)
            or votes.keys() != form["votes"].keys()
            or any(v not in ("yes", "no", "unsure") for v in votes.values())
        ):
            raise ValueError("复核编号或判断不完整")
        records.append((reviewer.strip().casefold(), votes))
    (first, a), (second, b) = records
    if first == second:
        raise ValueError("需要两位不同的复核者")
    agreed = {k for k in a if a[k] == b[k] != "unsure"}
    order = [k for k in form["votes"] if k in agreed and not k.startswith("V")]
    flags = set(run["screen"]["flags"]).intersection(order)
    events = {k for k in order if a[k] == "yes"}
    return {
        "paired_votes": {k: [a[k], b[k]] for k in form["votes"]},
        "unresolved": [k for k in form["votes"] if k not in agreed],
        "eligible_consensus": len(order),
        "consensus_only": metrics(order, events, flags) if order else None,
    }

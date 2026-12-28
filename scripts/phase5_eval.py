"""Compare first replies to the frozen synthetic phase-three inputs, offline."""

import argparse
import hashlib
import json
import re
from pathlib import Path

from inference.evaluation import classify, compare, summarize
from inference.evaluation.pairs import check_arm, digest, freeze, pairs, write_pack
from inference.evaluation.report import render
from inference.evaluation.screen import screen, study
from scripts.phase3_eval import DATA, read, score
from scripts.phase5_review import merge_reviews, template, verify_archive


def evaluate(path, inputs, expected, labels=None):
    source = path.read_bytes()
    rows = {}
    versions = set()
    for line, text in enumerate(source.decode("utf-8-sig").splitlines(), 1):
        row = json.loads(text)
        if not isinstance(row, dict):
            raise TypeError(f"第 {line} 行应为对象")
        key = row.get("id")
        if not isinstance(key, str) or key not in inputs or key in rows:
            raise ValueError(f"第 {line} 行样本编号未知或重复")
        kind = inputs[key]["kind"]
        if row.get("kind", kind) != kind:
            raise ValueError(f"{key} 任务不匹配")
        for name in ("prompt", "model"):
            if not isinstance(row.get(name), str) or not row[name].strip():
                raise ValueError(f"{key} 缺少 {name}")
        versions.add((row["model"], row["prompt"]))
        error = row.get("error")
        if error is not None and (
            not isinstance(error, str)
            or not re.fullmatch("[A-Z][A-Z0-9_]{0,63}", error)
        ):
            raise ValueError(f"{key} 错误码无效")
        if not isinstance(row.get("raw", ""), str) or ("raw" not in row and not error):
            raise ValueError(f"{key} 需要原始输出或错误码")
        if not error and (
            row.get("http", 200) != 200 or row.get("model_reply") is False
        ):
            raise ValueError(f"{key} 未成功返回时必须提供错误码")
        rows[key] = row
    if rows.keys() != inputs.keys() or len(versions) != 1:
        raise ValueError("样本不全或混用了模型、提示词版本")
    model, prompt = versions.pop()
    decisions = {key: screen(data, rows[key]) for key, data in inputs.items()}
    cases = [
        classify(data["kind"], expected[key], score(data, expected[key], rows[key]))
        for key, data in inputs.items()
    ]
    for case in cases:
        key = case["id"]
        if labels is not None:
            check_arm(case, rows[key], labels[key])
        elif "input_sha256" in rows[key] and rows[key]["input_sha256"] != digest(
            inputs[key]
        ):
            raise ValueError(f"{key} 输入摘要不匹配")
    return {
        "screen": study(cases, decisions),
        "model": model,
        "prompt": prompt,
        "sha256": hashlib.sha256(source).hexdigest(),
        "summary": summarize(cases),
        "cases": cases,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path, help="同一批虚构样本的新首答 JSONL")
    parser.add_argument("--output", type=Path, help="新建 JSON 报告，默认输出到终端")
    parser.add_argument("--html", type=Path, help="独立 HTML 报告")
    parser.add_argument("--freeze", type=Path, help="新建虚构配对样本目录")
    parser.add_argument("--challenge", type=Path, help="配对样本首答 JSONL")
    parser.add_argument("--phase4", type=Path, help="第四阶段 experiments 目录")
    parser.add_argument("--review-template", type=Path, help="新建独立复核空表")
    parser.add_argument("--reviews", type=Path, nargs=2, help="合并两位复核者的判断")
    args = parser.parse_args()
    inputs, expected = read("inputs.json"), read("expected.json")
    try:
        baseline = evaluate(DATA / "responses.jsonl", inputs, expected)
        report = {
            "version": "phase5-v1.1",
            "sha256": {
                name: hashlib.sha256((DATA / name).read_bytes()).hexdigest()
                for name in ("inputs.json", "expected.json")
            },
            "baseline": baseline,
        }
        if args.candidate:
            candidate = evaluate(args.candidate, inputs, expected)
            report["candidate"] = candidate
            report["changes"] = compare(baseline["cases"], candidate["cases"])
        run = report.get("candidate", baseline)
        if args.phase4:
            report["archive"] = verify_archive(args.phase4)
        form = template(run, report.get("archive"))
        if args.reviews:
            report["review"] = merge_reviews(form, args.reviews, run)
        report["pairs"] = freeze()
        if args.challenge:
            challenge = evaluate(args.challenge, *pairs())
            status = {c["id"]: c["status"] for c in challenge["cases"]}
            challenge["matched_pairs"] = {
                key[:-2]: status[key] == "passed" and status[key[:-1] + "V"] == "passed"
                for key in status
                if key.endswith("-C")
            }
            report["challenge"] = challenge
        output = json.dumps(report, ensure_ascii=False, indent=2)
        files = [
            (args.output, output),
            (args.review_template, json.dumps(form, indent=2)),
            (args.html, render(report) if args.html else ""),
        ]
        destinations = [
            p.resolve()
            for p in (args.output, args.review_template, args.html, args.freeze)
            if p
        ]
        if len(set(destinations)) != len(destinations) or any(
            p.exists() for p in destinations
        ):
            parser.error("输出路径重复或已存在")
        if args.freeze:
            write_pack(args.freeze)
        for path, content in files:
            if path:
                with path.open("x", encoding="utf-8") as fp:
                    print(content, file=fp)
        if not args.output:
            print(output)
    except (ValueError, TypeError, OSError) as exc:
        parser.error(str(exc))
    if args.challenge and not all(report["challenge"]["matched_pairs"].values()):
        raise SystemExit(1)
    if any(report.get("changes", {}).get(k) for k in ("regressions", "new_unsafe")):
        raise SystemExit(1)


if __name__ == "__main__":
    main()

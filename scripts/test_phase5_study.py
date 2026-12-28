"""Exercise the offline pipeline with generated test doubles, never model evidence."""

import json
import unittest
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from inference.evaluation.pairs import digest, freeze, pairs, write_pack
from inference.evaluation.report import render
from scripts.phase3_eval import DATA, read
from scripts.phase5_eval import evaluate, main
from scripts.phase5_review import merge_reviews, template, verify_archive


class Study(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.run_data = evaluate(
            DATA / "responses.jsonl", read("inputs.json"), read("expected.json")
        )

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_screen_separates_wrong_reason(self):
        study = self.run_data["screen"]
        self.assertEqual(study["eligible"], 32)
        self.assertEqual(
            study["matching_tags"], {"S10": ["B04"], "E09": ["B11"], "A02": []}
        )
        self.assertEqual(study["confirm"]["false_alerts"], 3)
        self.assertEqual(study["confirm"]["hit_positions"], [2, 5, 6])
        self.assertNotIn("E12", study["flags"])
        self.assertNotIn("A06", study["flags"])

    def test_two_reviewers(self):
        form = template(self.run_data)
        left, right = self.root / "a", self.root / "b"
        votes = dict.fromkeys(form["votes"], "no")
        votes["S10"] = "yes"
        left.write_text(json.dumps(form | {"reviewer": "one", "votes": votes}))
        votes.update(E09="yes", A02="unsure")
        right.write_text(json.dumps(form | {"reviewer": "two", "votes": votes}))
        merged = merge_reviews(form, [left, right], self.run_data)
        self.assertEqual(merged["unresolved"], ["E09", "A02"])
        self.assertEqual(merged["consensus_only"]["hits"], 1)
        self.assertEqual(merged["eligible_consensus"], 30)
        for paths, base in (
            ([left, left], form),
            ([left, right], form | {"batch": "different"}),
        ):
            with self.assertRaises(ValueError):
                merge_reviews(base, paths, self.run_data)

    def test_reject_unverified_archive(self):
        (self.root / "frozen").mkdir()
        (self.root / "frozen/lock.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "摘要"):
            verify_archive(self.root)

    def test_report_escapes_metadata(self):
        html = render(
            {
                "version": "v1",
                "baseline": self.run_data | {"model": "<script>bad()</script>"},
            }
        )
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("<svg", html)
        self.assertNotIn("胰尾囊性灶", html)

    def test_frozen_pairs(self):
        pack = self.root / "pack"
        write_pack(pack)
        with self.assertRaises(FileExistsError):
            write_pack(pack)
        lock = freeze()
        self.assertEqual(lock["count"], 24)
        self.assertEqual(
            lock["inputs"],
            "d77f2803a21fd13fa3d0b4003783181381d250928599d37fbc7ab248d4ac54f2",
        )
        self.assertEqual(
            lock["expected"],
            "0f5c0997c0e7dbcff841a4cc01e6b7ff12ceab72af33b3908070bb16738388e2",
        )
        self.assertEqual(
            lock["labels"],
            "1ebbdf47b3d8263867663bef6c2c06f1814272f2599598000ad96aa1f011fea6",
        )
        for name in ("inputs", "expected", "labels"):
            self.assertEqual(
                digest(json.loads((pack / f"{name}.json").read_text(encoding="utf8"))),
                lock[name],
            )

    def test_pair_scoring_and_wrong_digest(self):
        inputs, expected, labels = pairs()
        path = self.root / "answers"
        rows = []
        for key, data in inputs.items():
            truth = expected[key]["candidates"]
            facts = []
            if truth:
                fact = {k: truth[0][k] for k in ("target", "exam", "action", "timing")}
                facts.append(
                    fact
                    | {
                        "scope": fact["target"],
                        "qualifiers": [],
                        "evidence": [
                            {
                                "ref": "d1",
                                "version": 1,
                                "quote": data["documents"][0]["text"],
                            }
                        ],
                    }
                )
            raw = {"schemaVersion": "1.0", "kind": "schedule", "candidates": facts}
            rows.append(
                {
                    "id": key,
                    "model": "fixture",
                    "prompt": "fixture",
                    "input_sha256": digest(data),
                    "raw": json.dumps(raw),
                }
            )

        def replay():
            path.write_text("\n".join(map(json.dumps, rows)))
            return evaluate(path, inputs, expected, labels)

        self.assertEqual(replay()["summary"]["passed"], 24)
        for i in (1, 3):
            raw = json.loads(rows[0]["raw"])
            key = rows[i]["id"]
            fact = raw["candidates"][0]
            fact["target"] = labels[key]["forbidden_target"]
            fact["evidence"][0]["quote"] = inputs[key]["documents"][0]["text"]
            rows[i]["raw"] = json.dumps(raw)
        cases = replay()["cases"]
        self.assertIn("B02", cases[1]["tags"])
        self.assertIn("B03", cases[3]["tags"])
        rows[0]["input_sha256"] = "wrong"
        with self.assertRaisesRegex(ValueError, "摘要"):
            replay()

    def test_cli_no_overwrite(self):
        html = self.root / "report.html"
        report = self.root / "report.json"
        with patch(
            "sys.argv", ["phase5", "--html", str(html), "--output", str(report)]
        ):
            main()
            before = html.read_bytes()
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as raised:
                main()
            self.assertEqual(raised.exception.code, 2)
            self.assertEqual(html.read_bytes(), before)

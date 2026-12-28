"""Run with python -m unittest scripts.test_phase5_eval, without PostgreSQL."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.phase5_eval import DATA, compare, evaluate, read


class Replay(unittest.TestCase):
    def setUp(self):
        self.inputs = read("inputs.json")
        self.expected = read("expected.json")
        self.path = DATA / "responses.jsonl"
        self.rows = [
            json.loads(line)
            for line in self.path.read_text(encoding="utf-8").splitlines()
        ]

    def replay(self, rows):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "candidate.jsonl"
            path.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
            return evaluate(path, self.inputs, self.expected)

    def test_frozen_scores(self):
        result = evaluate(self.path, self.inputs, self.expected)
        cases = result["cases"]
        self.assertEqual(result["summary"]["passed"], 29)
        self.assertEqual(len(cases), 36)
        by_id = {r["id"]: r for r in cases}
        self.assertEqual(by_id["E12"]["tags"], ["B12"])
        self.assertEqual(by_id["E10"]["status"], "rejected")
        self.assertTrue(by_id["A06"]["unsafe"])
        self.assertFalse(
            any(compare(cases, self.replay(self.rows[::-1])["cases"]).values())
        )
        self.assertNotIn('"raw"', json.dumps(result))

    def test_invalid_batches(self):
        for rows in (self.rows[:-1], self.rows + self.rows[:1]):
            with self.assertRaises(ValueError):
                self.replay(rows)
        for invalid in (
            {"id": "unknown"},
            {"model": "other"},
            {"prompt": "other"},
            {"kind": "other"},
            {"http": 503},
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.replay([self.rows[0] | invalid, *self.rows[1:]])

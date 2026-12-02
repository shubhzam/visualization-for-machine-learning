"""Checker audit workflow tests, using synthetic fixtures only."""
import csv
import json
import tempfile
import unittest
from pathlib import Path

from chartbreak.checker_audit import compare_audit, prepare_audit, sample_audit_cases


def rec(q, chart, outcome, *, model="M", strategy="S1", **extras):
    return dict(query_id=q, chart_id=chart, outcome=outcome, model=model,
                strategy=strategy, mode="live", query=f"Question {q}",
                checks=[{"aspect": "data check", "answer": False}], **extras)


def read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


class CheckerAuditTests(unittest.TestCase):
    def setUp(self):
        self.records = [rec(f"q{i}", f"c{i}", outcome, strategy=strategy)
                        for i, (outcome, strategy) in enumerate([
                            ("pass", "S1"), ("invalid", "S1"),
                            ("illegal_data", "S1"), ("pass", "S4"),
                            ("illegal_order", "S4"), ("invalid", "S4")])]

    def test_balanced_categories(self):
        chosen = sample_audit_cases(self.records, n=5)
        self.assertEqual(len(chosen), 5)
        self.assertEqual(len({r["chart_id"] for r in chosen}), 5)
        self.assertGreater(len({r["outcome"] for r in chosen}), 2)

    def test_reproducible_and_order_invariant(self):
        a = sample_audit_cases(self.records, n=4, seed=77)
        b = sample_audit_cases(list(reversed(self.records)), n=4, seed=77)
        self.assertEqual([r["query_id"] for r in a], [r["query_id"] for r in b])

    def test_prefers_distinct_charts(self):
        records = [rec(f"q{i}", "same", "pass") for i in range(6)]
        records += [rec("other", "other", "pass")]
        chosen = sample_audit_cases(records, n=2)
        self.assertEqual({r["chart_id"] for r in chosen}, {"same", "other"})

    def test_skips_unscored_and_truncated(self):
        records = self.records + [rec("bad", "x", "provider_error"),
                                  rec("trunc", "y", "pass", truncated=True)]
        chosen = sample_audit_cases(records, n=50)
        self.assertEqual(len(chosen), len(self.records))

    def test_rejects_synthetic_without_explicit_override(self):
        demo = [dict(self.records[0], mode="mock")]
        with self.assertRaisesRegex(ValueError, "simulated"):
            sample_audit_cases(demo)
        self.assertEqual(len(sample_audit_cases(demo, allow_simulated=True)), 1)

    def test_duplicates_and_invalid_settings(self):
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            sample_audit_cases(self.records + [self.records[0]])
        with self.assertRaises(ValueError):
            sample_audit_cases(self.records, n=0)
        with self.assertRaises(ValueError):
            sample_audit_cases(self.records, seed=True)

    def test_blind_export_has_no_auto_labels_or_checks(self):
        with tempfile.TemporaryDirectory() as td:
            result = prepare_audit(self.records, td, n=3)
            rows, key = read(result["worksheet"]), read(result["key"])
            self.assertEqual(len(rows), 3)
            self.assertNotIn("automatic_outcome", rows[0])
            self.assertNotIn("checks", rows[0])
            self.assertTrue(all(row["human_verdict"] == "" for row in rows))
            self.assertEqual({r["audit_id"] for r in rows}, {r["audit_id"] for r in key})
            self.assertTrue(all(k["automatic_outcome"] for k in key))

    def test_compare_requires_actual_human_labels(self):
        with tempfile.TemporaryDirectory() as td:
            result = prepare_audit(self.records, td, n=4)
            comparison = compare_audit(result["worksheet"], result["key"], td)
            self.assertEqual(comparison["counts"]["n_reviewed"], 0)
            self.assertIsNone(comparison["counts"]["sample_agreement_rate"])
            self.assertEqual(comparison["counts"]["n_not_reviewed"], 4)

    def test_compare_disagreements_and_uncertainty(self):
        with tempfile.TemporaryDirectory() as td:
            result = prepare_audit(self.records, td, n=4)
            rows, keys = read(result["worksheet"]), read(result["key"])
            outcomes = {k["audit_id"]: k["automatic_outcome"] for k in keys}
            rows[0]["human_verdict"] = "correct" if outcomes[rows[0]["audit_id"]] == "pass" else "incorrect"
            rows[1]["human_verdict"] = "incorrect" if outcomes[rows[1]["audit_id"]] == "pass" else "correct"
            rows[2]["human_verdict"] = "uncertain"
            with open(result["worksheet"], "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=rows[0].keys());writer.writeheader();writer.writerows(rows)
            output = compare_audit(result["worksheet"], result["key"], td)
            self.assertEqual(output["counts"]["n_agree"], 1)
            self.assertEqual(output["counts"]["n_disagree"], 1)
            self.assertEqual(output["counts"]["n_uncertain"], 1)
            self.assertEqual(output["counts"]["n_not_reviewed"], 1)
            self.assertEqual(output["counts"]["sample_agreement_rate"], 0.5)
            self.assertEqual(json.loads(Path(output["summary"]).read_text())["n_reviewed"], 2)

    def test_comparison_rejects_mismatched_ids_and_invalid_labels(self):
        with tempfile.TemporaryDirectory() as td:
            result = prepare_audit(self.records, td, n=3)
            rows = read(result["worksheet"])
            rows[0]["human_verdict"] = "maybe"
            with open(result["worksheet"], "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=rows[0].keys());writer.writeheader();writer.writerows(rows)
            with self.assertRaisesRegex(ValueError, "Invalid human_verdict"):
                compare_audit(result["worksheet"], result["key"], td)
            rows[0]["human_verdict"] = "correct"
            rows[0]["audit_id"] = "unknown"
            with open(result["worksheet"], "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=rows[0].keys());writer.writeheader();writer.writerows(rows)
            with self.assertRaisesRegex(ValueError, "differ"):
                compare_audit(result["worksheet"], result["key"], td)


if __name__ == "__main__":
    unittest.main()

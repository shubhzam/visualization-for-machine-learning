"""Integration tests for the paired strategy evaluation summary."""
import csv
import json
import tempfile
import unittest
from pathlib import Path

from chartbreak.evaluation_summary import evaluation_table, write_evaluation_table


def row(q, chart, strategy, outcome, model="M", **extra):
    return dict(query_id=q, chart_id=chart, strategy=strategy,
                outcome=outcome, model=model, mode="live", **extra)


class EvaluationSummaryTests(unittest.TestCase):
    def test_pairwise_summary_combines_mcnemar_bootstrap_holm(self):
        records = []
        for i in range(10):
            for s in ("S1", "S2", "S4"):
                outcome = "pass" if s == "S4" else ("pass" if i < 3 else "invalid")
                records.append(row(f"q{i}", f"c{i}", s, outcome))
        results = evaluation_table(records, strategies=("S1", "S2", "S4"), resamples=100)
        self.assertEqual(len(results), 3)
        s1_s4 = next(x for x in results if x["strategy_a"] == "S1" and x["strategy_b"] == "S4")
        self.assertEqual(s1_s4["n_pairs"], 10)
        self.assertEqual(s1_s4["n_charts"], 10)
        self.assertAlmostEqual(s1_s4["delta_pass_rate"], 0.7)
        self.assertLessEqual(s1_s4["ci_low"], 0.7)
        self.assertGreaterEqual(s1_s4["ci_high"], 0.7)
        self.assertIsNotNone(s1_s4["p_adjusted"])

    def test_exclusions_consistent_across_estimators(self):
        rows = [row("q1", "c1", "S1", "invalid"), row("q1", "c1", "S4", "pass"),
                row("q2", "c2", "S1", "pass"), row("q2", "c2", "S4", "provider_error"),
                row("q3", "c3", "S1", "pass")]
        result = evaluation_table(rows, strategies=("S1", "S4"))[0]
        self.assertEqual(result["n_pairs"], 1)
        self.assertIsNone(result["ci_low"])
        self.assertAlmostEqual(result["delta_pass_rate"], 1.0)

    def test_multiple_models_stay_separate(self):
        rows = [row("q", "c", "S1", "pass", model=m)
                for m in ("M", "N")]
        rows += [row("q", "c", "S4", "pass", model=m) for m in ("M", "N")]
        result = evaluation_table(rows, strategies=("S1", "S4"))
        self.assertEqual([r["model"] for r in result], ["M", "N"])
        self.assertTrue(all(r["p_adjusted"] == 1.0 for r in result))

    def test_no_matched_queries(self):
        results = evaluation_table([row("q", "c", "S1", "pass")], strategies=("S1", "S4"))
        self.assertEqual(results[0]["n_pairs"], 0)
        self.assertIsNone(results[0]["p_adjusted"])
        self.assertIsNone(results[0]["ci_high"])

    def test_simulation_guard(self):
        records = [dict(row("q", "c", "S1", "pass"), mode="demo")]
        with self.assertRaisesRegex(ValueError, "Simulated"):
            evaluation_table(records)
        self.assertEqual(len(evaluation_table(records, strategies=("S1", "S4"), allow_simulated=True)), 1)

    def test_csv_and_json_export(self):
        records = [row("q", "c", "S1", "invalid"), row("q", "c", "S4", "pass")]
        with tempfile.TemporaryDirectory() as tmp:
            output = write_evaluation_table(records, tmp, strategies=("S1", "S4"))
            with Path(output["csv"]).open(newline="", encoding="utf-8") as f:
                csv_rows = list(csv.DictReader(f))
            json_rows = json.loads(Path(output["json"]).read_text(encoding="utf-8"))
            self.assertEqual(len(csv_rows), 1)
            self.assertEqual(json_rows[0]["n_pairs"], 1)
            self.assertEqual(csv_rows[0]["strategy_b"], "S4")

    def test_invalid_strategy_config(self):
        with self.assertRaises(ValueError):
            evaluation_table([], strategies=("S1", "S1"))
        with self.assertRaises(ValueError):
            evaluation_table([], strategies=("S1",))


if __name__ == "__main__":
    unittest.main()

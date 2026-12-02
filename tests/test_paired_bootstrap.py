"""Tests for chart-level paired bootstrap (no VisEval download needed)."""
import unittest

from chartbreak.paired_bootstrap import paired_chart_bootstrap


def row(query, chart, strategy, outcome, **extra):
    return dict(query_id=query, chart_id=chart, model="M", strategy=strategy,
                outcome=outcome, **extra)


class PairedChartBootstrapTests(unittest.TestCase):
    def test_direction_and_rates(self):
        records = [row("q1", "c1", "S1", "invalid"), row("q1", "c1", "S4", "pass"),
                   row("q2", "c2", "S1", "pass"), row("q2", "c2", "S4", "pass")]
        result = paired_chart_bootstrap(records, "M", resamples=100)
        self.assertEqual(result["n_pairs"], 2)
        self.assertEqual(result["n_charts"], 2)
        self.assertEqual(result["pass_rate_a"], .5)
        self.assertEqual(result["pass_rate_b"], 1.0)
        self.assertEqual(result["delta_pass_rate"], .5)
        self.assertLessEqual(result["ci_low"], .5)
        self.assertGreaterEqual(result["ci_high"], .5)

    def test_resamples_charts_not_individual_paraphrases(self):
        # Chart c1 has three paraphrases; c2 has one. Possible bootstrap
        # estimates are 1.0, 0.75 and 0.0, never 0.25 or 0.5.
        records = []
        for q in ("q1", "q2", "q3"):
            records.extend([row(q, "c1", "S1", "invalid"), row(q, "c1", "S4", "pass")])
        records.extend([row("q4", "c2", "S1", "pass"), row("q4", "c2", "S4", "pass")])
        result = paired_chart_bootstrap(records, "M", resamples=500, seed=7)
        self.assertEqual(result["n_pairs"], 4)
        self.assertEqual(result["n_charts"], 2)
        self.assertEqual(result["delta_pass_rate"], .75)
        self.assertEqual(result["ci_low"], 0.0)
        self.assertEqual(result["ci_high"], 1.0)

    def test_ignores_unmatched_and_failed_provider_results(self):
        records = [row("q1", "c1", "S1", "pass"), row("q1", "c1", "S4", "pass"),
                   row("q2", "c2", "S1", "provider_error"), row("q2", "c2", "S4", "pass"),
                   row("q3", "c3", "S1", "pass"),
                   row("q4", "c4", "S4", "pass"),
                   row("q5", "c5", "S1", "pass", truncated=True),
                   row("q5", "c5", "S4", "pass")]
        result = paired_chart_bootstrap(records, "M")
        self.assertEqual(result["n_pairs"], 1)
        self.assertEqual(result["n_excluded_or_unmatched"], 4)
        self.assertIsNone(result["ci_low"])

    def test_no_pairs(self):
        result = paired_chart_bootstrap([], "M")
        self.assertEqual(result["n_pairs"], 0)
        self.assertIsNone(result["delta_pass_rate"])
        self.assertIsNone(result["ci_low"])

    def test_identical_results_are_zero(self):
        records = []
        for q, chart, outcome in [("a", "c1", "pass"), ("b", "c2", "illegal_data")]:
            records += [row(q, chart, s, outcome) for s in ("S1", "S4")]
        result = paired_chart_bootstrap(records, "M", seed=3)
        self.assertEqual((result["delta_pass_rate"], result["ci_low"], result["ci_high"]), (0, 0, 0))

    def test_repeatability_and_order_invariance(self):
        records = []
        for i in range(10):
            records += [row(str(i), f"c{i}", "S1", "pass" if i % 3 == 0 else "invalid"),
                        row(str(i), f"c{i}", "S4", "pass" if i % 2 == 0 else "invalid")]
        a = paired_chart_bootstrap(records, "M", seed=123)
        b = paired_chart_bootstrap(list(reversed(records)), "M", seed=123)
        self.assertEqual(a, b)

    def test_chart_id_mismatch(self):
        records = [row("q", "c1", "S1", "pass"), row("q", "c2", "S4", "pass")]
        with self.assertRaisesRegex(ValueError, "mismatch"):
            paired_chart_bootstrap(records, "M")

    def test_duplicate_query(self):
        records = [row("q", "c1", "S1", "pass"), row("q", "c1", "S1", "pass")]
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            paired_chart_bootstrap(records, "M")

    def test_input_validation(self):
        with self.assertRaises(ValueError):
            paired_chart_bootstrap([], "M", "S1", "S1")
        with self.assertRaises(ValueError):
            paired_chart_bootstrap([], "M", resamples=0)
        with self.assertRaises(ValueError):
            paired_chart_bootstrap([], "M", confidence=1.0)


if __name__ == "__main__":
    unittest.main()

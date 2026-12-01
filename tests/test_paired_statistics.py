"""Unit tests for exact paired comparisons; no external packages required."""
import unittest

from chartbreak.analysis import (
    mcnemar_exact_pvalue, paired_mcnemar, holm_correction, compare_strategies,
)


def result(qid, strategy, outcome, model='model-a', chart_id=None, **extra):
    return dict(query_id=qid, chart_id=chart_id or qid, strategy=strategy,
                model=model, outcome=outcome, **extra)


class PairedStatisticsTests(unittest.TestCase):
    def test_exact_small_sample_and_no_discordance(self):
        self.assertEqual(mcnemar_exact_pvalue(0, 0), 1.0)
        self.assertEqual(mcnemar_exact_pvalue(0, 1), 1.0)
        self.assertAlmostEqual(mcnemar_exact_pvalue(0, 5), 0.0625)
        self.assertAlmostEqual(mcnemar_exact_pvalue(1, 5), 0.21875)
        self.assertEqual(mcnemar_exact_pvalue(4, 4), 1.0)
        self.assertEqual(mcnemar_exact_pvalue(0, 10), 2 / 1024)

    def test_invalid_counts(self):
        with self.assertRaises(ValueError):
            mcnemar_exact_pvalue(-1, 3)
        with self.assertRaises(ValueError):
            mcnemar_exact_pvalue(1.5, 2)

    def test_matched_counts_ignore_errors_and_unpaired(self):
        records = [
            result('q1', 'S1', 'pass'), result('q1', 'S4', 'pass'),
            result('q2', 'S1', 'pass'), result('q2', 'S4', 'invalid'),
            result('q3', 'S1', 'illegal_data'), result('q3', 'S4', 'pass'),
            result('q4', 'S1', 'invalid'), result('q4', 'S4', 'illegal_order'),
            result('q5', 'S1', 'provider_error'), result('q5', 'S4', 'pass'),
            result('q6', 'S1', 'pass', truncated=True), result('q6', 'S4', 'pass'),
            result('q7', 'S1', 'pass'),
            result('q1', 'S1', 'pass', model='other-model'),
        ]
        s = paired_mcnemar(records, 'model-a')
        self.assertEqual((s['n_pairs'], s['n_both_pass'], s['n_a_only'],
                          s['n_b_only'], s['n_neither_pass']), (4, 1, 1, 1, 1))
        self.assertEqual(s['pass_rate_a'], 0.5)
        self.assertEqual(s['pass_rate_b'], 0.5)
        self.assertEqual(s['delta_pass_rate'], 0)
        self.assertEqual(s['p_value'], 1)

    def test_empty_comparison_and_mismatch(self):
        s = paired_mcnemar([result('q', 'S1', 'pass')], 'model-a')
        self.assertEqual(s['n_pairs'], 0)
        self.assertIsNone(s['p_value'])
        with self.assertRaises(ValueError):
            paired_mcnemar([result('q', 'S1', 'pass')], 'model-a', 'S1', 'S1')
        with self.assertRaises(ValueError):
            paired_mcnemar([result('q', 'S1', 'pass'), result('q', 'S1', 'pass')], 'model-a')
        with self.assertRaises(ValueError):
            paired_mcnemar([result('q', 'S1', 'pass', chart_id='a'),
                            result('q', 'S4', 'pass', chart_id='b')], 'model-a')

    def test_holm_monotonic_and_missing(self):
        rows = [{'p_value': .03}, {'p_value': .01}, {'p_value': .04}, {'p_value': None}]
        out = holm_correction(rows)
        self.assertEqual([x['p_adjusted'] for x in out], [.06, .03, .06, None])
        self.assertEqual([x['significant'] for x in out], [False, True, False, None])
        self.assertEqual(rows[0], {'p_value': .03})  # no mutation

    def test_all_strategy_pairs(self):
        records = []
        for q in range(8):
            for s in ('S1', 'S2', 'S3', 'S4'):
                records.append(result(str(q), s, 'pass' if s == 'S4' else 'invalid'))
        out = compare_strategies(records, 'model-a')
        self.assertEqual(len(out), 6)
        self.assertTrue(all(x['n_pairs'] == 8 for x in out))
        self.assertTrue(all(x['p_adjusted'] is not None for x in out))


if __name__ == '__main__':
    unittest.main()

"""Tests for scripts/export_ground_truth.py."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'export_ground_truth.py'
VQL = ('Visualize SCATTER SELECT SALARY , COMMISSION_PCT FROM employees '
       'WHERE employee_id NOT IN (SELECT employee_id FROM job_history)')


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding='utf-8')


class ExportGroundTruthTests(unittest.TestCase):
    def export(self, root, tables_per_case):
        vis_obj = dict(chart='scatter', x_name='SALARY', y_name='COMMISSION_PCT', x_data=[[1]], y_data=[[2]],
                       classify=[], describe='', sort=None)
        write(root / 'data' / 'visEval.json', {'7': dict(db_id='hr_1', vis_obj=vis_obj, vis_query=dict(VQL=VQL))})
        write(root / 'data' / 'databases' / 'db_tables.json', {'hr_1': ['employees', 'job_history', 'jobs']})
        write(root / 'run' / 'dashboard.json', {'cases': [dict(chart_id='7', tables=t) for t in tables_per_case]})
        result = subprocess.run([sys.executable, str(SCRIPT), str(root / 'run'), '--dataset', str(root / 'data'),
                                 '--out', str(root / 'out.json')], capture_output=True, text=True)
        out = root / 'out.json'
        return result, json.loads(out.read_text(encoding='utf-8')) if out.exists() else None

    def test_flags_a_table_the_model_was_not_given(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, out = self.export(Path(tmp), [['db/hr_1/employees.csv']] * 2)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(out['7']['tables_not_given'], ['job_history'])
            self.assertEqual(out['7']['vql'], VQL)
            self.assertEqual(out['7']['vis_obj']['y_data'], [[2]])

    def test_nothing_flagged_when_every_table_was_given(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, out = self.export(Path(tmp), [['db/hr_1/employees.csv', 'db/hr_1/job_history.csv']])
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(out['7']['tables_not_given'], [])

    def test_refuses_runs_that_disagree_on_tables(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, out = self.export(Path(tmp), [['db/hr_1/employees.csv'],
                                                  ['db/hr_1/employees.csv', 'db/hr_1/job_history.csv']])
            self.assertNotEqual(result.returncode, 0)
            self.assertIsNone(out)


if __name__ == '__main__':
    unittest.main()

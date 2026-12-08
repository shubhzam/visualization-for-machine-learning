"""Runs tests/test_web_model.mjs, which checks the dashboard logic against the committed API run."""
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which('node'), 'needs node')
class WebModelTests(unittest.TestCase):
    def test_dashboard_logic_matches_the_exported_run(self):
        result = subprocess.run(['node', 'tests/test_web_model.mjs', 'results/api_comparison_2026-12-07'],
                                cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

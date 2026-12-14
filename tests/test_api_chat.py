import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import api_chat  # noqa: E402
import web_chat as web  # noqa: E402

IDS = ['988@x_name@DESC:0', '406@x_name@ASC:0', '1317:1']
CODE = '```python\nimport matplotlib.pyplot as plt\n```\n'


class QuerySpaceFixTest(unittest.TestCase):
    """Qwen2.5-Coder wrote '### QUERY988@x_name@DESC:0', which parse_reply did not see."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        patcher = patch.object(api_chat.ApiConfig, 'work_dir', Path(self.tmp.name))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)

    def test_missing_space_is_fixed_for_a_requested_id(self):
        reply = f'### QUERY 1317:1\n{CODE}\n### QUERY988@x_name@DESC:0\n{CODE}\n**QUERY406@x_name@ASC:0**\n{CODE}'
        self.assertEqual(list(web.parse_reply(reply)), ['1317:1'])
        fixed = api_chat.fix_query_space(reply, IDS, 'qwen/S1/02')
        self.assertIn('### QUERY 988@x_name@DESC:0\n', fixed)
        self.assertIn('**QUERY 406@x_name@ASC:0**\n', fixed)
        self.assertEqual(list(web.parse_reply(fixed)), ['1317:1', '988@x_name@DESC:0', '406@x_name@ASC:0'])
        self.assertEqual(api_chat.answered(fixed, IDS, False), IDS)

    def test_every_fix_is_logged(self):
        api_chat.fix_query_space(f'### QUERY988@x_name@DESC:0\n{CODE}', IDS, 'qwen/S2/03')
        rows = (Path(self.tmp.name) / 'header_fixes.tsv').read_text().splitlines()
        self.assertEqual([row.split('\t')[1:] for row in rows], [['qwen', 'S2', '03', '988@x_name@DESC:0']])

    def test_unrequested_or_inexact_ids_are_left_alone(self):
        for reply in [f'### QUERY999@x_name@DESC:0\n{CODE}',    # not asked for in this request
                      f'### QUERY988@x_name@DESC:1\n{CODE}',    # close but not exact
                      f'### QUERY988\n{CODE}',                  # shortened, no :n suffix
                      f'### QUERY 988@x_name@DESC:0\n{CODE}']:  # already correct
            self.assertEqual(api_chat.fix_query_space(reply, IDS, 'qwen/S1/01'), reply)
        self.assertFalse((Path(self.tmp.name) / 'header_fixes.tsv').exists())

    def test_fix_runs_before_restore_ids(self):
        reply = f'### QUERY988@x_name@DESC:0\n{CODE}### QUERY 406\n{CODE}'
        fixed = api_chat.restore_ids(api_chat.fix_query_space(reply, IDS), IDS)
        self.assertEqual(list(web.parse_reply(fixed)), ['988@x_name@DESC:0', '406@x_name@ASC:0'])


if __name__ == '__main__':
    unittest.main()

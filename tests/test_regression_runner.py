"""Verify test failures and stalled children cannot be reported as CI success."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

RUNNER = Path(__file__).resolve().parents[1] / 'tools' / 'run_regression.py'


class RegressionRunnerTests(unittest.TestCase):
    def run_case(self, body, timeout=10):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'test_sample.py').write_text(
                'import unittest, time\nclass Sample(unittest.TestCase):\n'
                '    def test_sample(self):\n        ' + body + '\n', encoding='utf-8')
            log = root / 'run.log'
            result = subprocess.run([sys.executable, str(RUNNER), '--start-directory', str(root),
                                     '--log', str(log), '--timeout', str(timeout)],
                                    capture_output=True, text=True, encoding='utf-8', timeout=20)
            return result, log.read_text(encoding='utf-8')

    def test_success_and_failure_preserve_status_and_log(self):
        for body, code, message in [('self.assertTrue(True)', 0, 'OK'),
                                    ('self.fail("injected failure")', 1, 'injected failure')]:
            with self.subTest(code=code):
                result, log = self.run_case(body)
                self.assertEqual(result.returncode, code, result.stdout + result.stderr)
                self.assertIn(message, log)
                self.assertIn(message, result.stdout)

    def test_timeout_preserves_output_and_returns_124(self):
        result, log = self.run_case('print("child started", flush=True); time.sleep(30)', 2)
        self.assertEqual(result.returncode, 124, result.stdout + result.stderr)
        self.assertIn('child started', log)
        self.assertIn('Regression timeout', log)

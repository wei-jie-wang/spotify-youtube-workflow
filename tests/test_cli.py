import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class CLITests(unittest.TestCase):
    def run_cli(self, *arguments):
        with tempfile.TemporaryDirectory() as directory:
            environment = dict(os.environ, PYTHONIOENCODING="cp1252", PYTHONUTF8="0")
            return subprocess.run(
                [sys.executable, "-m", "app", "--root", directory, *arguments],
                cwd=Path(__file__).resolve().parents[1],
                env=environment, capture_output=True, timeout=20,
            )

    def test_validation_outputs_utf8_under_legacy_encoding(self):
        result = self.run_cli("validate-all")
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8"))
        self.assertIn("\u9a57\u8b49\u901a\u904e", result.stdout.decode("utf-8"))

    def test_errors_output_utf8_under_legacy_encoding(self):
        result = self.run_cli("validate", "../invalid")
        self.assertEqual(result.returncode, 1)
        self.assertIn("\u932f\u8aa4", result.stderr.decode("utf-8"))
        self.assertNotIn(b"UnicodeEncodeError", result.stderr)

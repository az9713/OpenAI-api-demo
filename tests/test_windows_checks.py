import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from openai_api_lab.fixtures import create_fixtures
from windows_checks import smoke


class WindowsChecksTests(unittest.TestCase):
    def test_smoke_records_failure_and_continues_through_batch(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)

            def run_fake(arguments, directory, env_file, name):
                if name == "fixtures":
                    create_fixtures(arguments[1])
                return {"check": name, "exit_code": int(name == "01-deep-dive")}

            with patch("windows_checks.run_command", side_effect=run_fake), patch(
                "windows_checks.make_windows_recording", return_value=None
            ):
                self.assertEqual(smoke(root, root / ".env", None), 1)
            results = json.loads((root / "windows-checks.json").read_text(encoding="utf-8"))
            self.assertEqual(len(results), 10)
            self.assertEqual(results[0]["exit_code"], 1)
            self.assertIsNone(results[7]["exit_code"])
            self.assertEqual(results[-1]["check"], "10-batch-submit")
            self.assertEqual(results[-1]["exit_code"], 0)

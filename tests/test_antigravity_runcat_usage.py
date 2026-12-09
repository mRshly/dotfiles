import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

SCRIPT = (
    Path(__file__).parents[1]
    / "dot_gemini"
    / "antigravity-cli"
    / "runcat_usage.py"
)


def load_module():
    spec = importlib.util.spec_from_file_location("antigravity_runcat_usage", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


MODULE = load_module()


class SnapshotTests(unittest.TestCase):
    def test_builds_snapshot_with_model_context_and_used_quotas(self):
        now = datetime(2026, 12, 9, 21, 42, 12, tzinfo=timezone.utc)
        payload = {
            "model": {"display_name": "Gemini 4 Neon (High)"},
            "context_window": {"used_percentage": 14.24},
            "quota": {
                "gemini-5h": {
                    "remaining_fraction": 0.4644,
                    "reset_in_seconds": 1 * 3600 + 34 * 60,
                },
                "gemini-weekly": {
                    "remaining_fraction": 0.8625,
                    "reset_time": "2026-12-16T18:18:08Z",
                },
            },
        }
        snapshot = MODULE.build_snapshot(payload, now=now)

        self.assertEqual(snapshot["title"], "Antigravity")
        self.assertEqual(snapshot["symbol"], "staroflife")
        self.assertEqual(snapshot["metricsBarValue"], "14.2%")
        self.assertEqual(snapshot["lastUpdatedDate"], "2026-12-09T21:42:12Z")
        self.assertEqual(
            snapshot["metrics"],
            [
                {"title": "Model", "formattedValue": "Gemini 4 Neon (High)"},
                {
                    "title": "Context",
                    "formattedValue": "14.2%",
                    "normalizedValue": 0.1424,
                },
                {
                    "title": "5h",
                    "formattedValue": "53.6% (1h34m)",
                    "normalizedValue": 0.5356,
                },
                {
                    "title": "7d",
                    "formattedValue": "13.7% (6d20h)",
                    "normalizedValue": 0.1375,
                },
            ],
        )

    def test_omits_context_and_bar_value_when_context_missing(self):
        payload = {
            "model": {"display_name": "Claude Opus 5.5"},
            "quota": {
                "3p-5h": {"remaining_fraction": 1.0},
                "3p-weekly": {"remaining_fraction": 0.75},
            },
        }
        snapshot = MODULE.build_snapshot(
            payload, now=datetime(2026, 12, 10, 0, 0, 0, tzinfo=timezone.utc)
        )

        self.assertNotIn("metricsBarValue", snapshot)
        self.assertEqual(
            snapshot["metrics"],
            [
                {"title": "Model", "formattedValue": "Claude Opus 5.5"},
                {"title": "5h", "formattedValue": "0%", "normalizedValue": 0.0},
                {"title": "7d", "formattedValue": "25%", "normalizedValue": 0.25},
            ],
        )

    def test_returns_none_for_empty_payload(self):
        self.assertIsNone(MODULE.build_snapshot({}))
        self.assertIsNone(MODULE.build_snapshot(None))


class MainTests(unittest.TestCase):
    def run_script(self, payload_text: str, output: Path) -> subprocess.CompletedProcess:
        env = os.environ.copy()
        env["RUNCAT_OUT_FILE"] = str(output)
        return subprocess.run(
            [sys.executable, str(SCRIPT)],
            input=payload_text,
            text=True,
            capture_output=True,
            env=env,
            check=False,
        )

    def test_writes_valid_snapshot_atomically(self):
        payload = {
            "model": {"display_name": "Gemini 4 Neon (High)"},
            "context_window": {"used_percentage": 20.0},
            "quota": {
                "gemini-5h": {"remaining_fraction": 0.5, "reset_in_seconds": 3600},
            },
        }
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "nested" / "runcat-usage.json"
            result = self.run_script(json.dumps(payload), output)
            snapshot = json.loads(output.read_text(encoding="utf-8"))
            leftovers = list(output.parent.glob(".runcat-*"))

        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr, "")
        self.assertEqual(leftovers, [])
        self.assertEqual(snapshot["metricsBarValue"], "20%")

    def test_bad_input_preserves_previous_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "runcat-usage.json"
            output.write_text('{"keep": true}', encoding="utf-8")

            result = self.run_script("not json", output)

            self.assertEqual(result.returncode, 0)
            self.assertEqual(output.read_text(encoding="utf-8"), '{"keep": true}')


if __name__ == "__main__":
    unittest.main()

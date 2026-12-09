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
    / "executable_usage-statusline.py"
)


def load_module():
    spec = importlib.util.spec_from_file_location("antigravity_usage_statusline", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


MOD = load_module()


class AntigravityUsageStatuslineTests(unittest.TestCase):
    def run_script(self, stdin_text: str, runcat_out: Path) -> str:
        env = os.environ.copy()
        env["RUNCAT_OUT_FILE"] = str(runcat_out)
        return subprocess.check_output(
            [sys.executable, str(SCRIPT)],
            input=stdin_text,
            text=True,
            env=env,
        ).rstrip("\n")

    def test_renders_5h_and_weekly_with_colors_and_reset_countdown(self):
        payload = {
            "model": {"id": "Gemini 4 Neon (High)", "display_name": "Gemini 4 Neon (High)"},
            "context_window": {"used_percentage": 14.24},
            "quota": {
                "gemini-weekly": {
                    "remaining_fraction": 0.8625,
                    "reset_in_seconds": 6 * 86400 + 20 * 3600 + 35 * 60,
                },
                "gemini-5h": {
                    "remaining_fraction": 0.4644,
                    "reset_in_seconds": 1 * 3600 + 34 * 60 + 20,
                },
            },
        }
        with tempfile.TemporaryDirectory() as directory:
            out_file = Path(directory) / "runcat-usage.json"
            output = self.run_script(json.dumps(payload), out_file)
            snapshot = json.loads(out_file.read_text(encoding="utf-8"))

        self.assertEqual(
            output,
            f"{MOD.YELLOW}5h 46% left (1h34m){MOD.RESET}"
            f"{MOD.SEPARATOR}"
            f"{MOD.GREEN}7d 86% left (6d20h){MOD.RESET}",
        )
        self.assertEqual(snapshot["title"], "Antigravity")
        self.assertEqual(snapshot["metricsBarValue"], "14.2%")

    def test_right_aligns_output_using_terminal_width(self):
        payload = {
            "terminal_width": 80,
            "model": {"display_name": "Gemini 4 Neon (High)"},
            "quota": {
                "gemini-5h": {
                    "remaining_fraction": 0.4644,
                    "reset_in_seconds": 1 * 3600 + 34 * 60,
                },
                "gemini-weekly": {
                    "remaining_fraction": 0.8625,
                    "reset_in_seconds": 6 * 86400 + 20 * 3600,
                },
            },
        }
        output = MOD.render(payload)
        expected_plain = "5h 46% left (1h34m) | 7d 86% left (6d20h)"
        expected_padding = 80 - MOD.RIGHT_MARGIN - len(expected_plain)
        self.assertTrue(output.startswith(" " * expected_padding + MOD.YELLOW))
        self.assertEqual(MOD.visible_width(output), 80 - MOD.RIGHT_MARGIN)

    def test_does_not_pad_when_terminal_width_is_narrow(self):
        payload = {
            "terminal_width": 10,
            "quota": {
                "gemini-5h": {
                    "remaining_fraction": 0.4644,
                    "reset_in_seconds": 3600,
                },
            },
        }
        output = MOD.render(payload)
        self.assertEqual(output, f"{MOD.YELLOW}5h 46% left (1h){MOD.RESET}")

    def test_computes_countdown_from_reset_time_when_seconds_absent(self):
        now = datetime(2026, 12, 9, 21, 42, 12, tzinfo=timezone.utc)
        payload = {
            "model": {"display_name": "Gemini 4 Carbon"},
            "quota": {
                "gemini-5h": {
                    "remaining_fraction": 0.15,
                    "reset_time": "2026-12-09T22:27:12Z",
                },
                "gemini-weekly": {
                    "remaining_fraction": 0.50,
                    "reset_time": "2026-12-10T21:42:12Z",
                },
            },
        }
        output = MOD.render(payload, now=now)
        self.assertEqual(
            output,
            f"{MOD.RED}5h 15% left (45m){MOD.RESET}"
            f"{MOD.SEPARATOR}"
            f"{MOD.GREEN}7d 50% left (1d){MOD.RESET}",
        )

    def test_selects_third_party_group_for_claude_or_gpt_models(self):
        payload = {
            "model": {"id": "Claude Opus 5.5", "display_name": "Claude Opus 5.5"},
            "quota": {
                "gemini-5h": {"remaining_fraction": 0.4, "reset_in_seconds": 3600},
                "gemini-weekly": {"remaining_fraction": 0.8, "reset_in_seconds": 86400},
                "3p-5h": {"remaining_fraction": 1.0},
                "3p-weekly": {"remaining_fraction": 0.9, "reset_in_seconds": 7200},
            },
        }
        output = MOD.render(payload)
        self.assertEqual(
            output,
            f"{MOD.GREEN}5h 100% left{MOD.RESET}"
            f"{MOD.SEPARATOR}"
            f"{MOD.GREEN}7d 90% left (2h){MOD.RESET}",
        )

    def test_falls_back_to_available_group_when_preferred_missing(self):
        payload = {
            "model": {"display_name": "Claude Sonnet 5.5"},
            "quota": {
                "gemini-weekly": {
                    "remaining_fraction": 0.9378,
                    "reset_in_seconds": 45,
                },
            },
        }
        output = MOD.render(payload)
        self.assertEqual(output, f"{MOD.GREEN}7d 94% left (<1m){MOD.RESET}")

    def test_handles_disabled_buckets_clamping_and_past_reset_time(self):
        now = datetime(2026, 12, 10, 0, 0, 0, tzinfo=timezone.utc)
        payload = {
            "model": None,
            "quota": {
                "gemini-5h": {
                    "remaining_fraction": -0.2,
                    "reset_time": "2026-12-09T23:59:00Z",
                },
                "gemini-weekly": {
                    "remaining_fraction": 1.2,
                    "disabled": True,
                },
            },
        }
        output = MOD.render(payload, now=now)
        self.assertEqual(output, f"{MOD.RED}5h 0% left{MOD.RESET}")

    def test_supports_remaining_amount_buckets(self):
        payload = {
            "quota": {
                "gemini-5h": {
                    "remaining_amount": 120,
                    "reset_in_seconds": 1800,
                },
            },
        }
        output = MOD.render(payload)
        self.assertEqual(output, f"{MOD.GREEN}5h 120 left (30m){MOD.RESET}")

    def test_shows_unavailable_when_quota_missing_or_stdin_invalid(self):
        with tempfile.TemporaryDirectory() as directory:
            out_file = Path(directory) / "runcat-usage.json"
            self.assertEqual(self.run_script("{}", out_file), MOD.UNAVAILABLE)
            self.assertEqual(self.run_script("", out_file), MOD.UNAVAILABLE)
            self.assertEqual(self.run_script("not json", out_file), MOD.UNAVAILABLE)
            self.assertFalse(out_file.exists())


if __name__ == "__main__":
    unittest.main()

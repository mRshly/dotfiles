import json
import subprocess
import sys
import unittest
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "private_dot_codex" / "usage-statusline.py"


class UsageStatuslineTests(unittest.TestCase):
    def read_footer(self, rate_limits):
        def request(method, params):
            return {"jsonrpc": "2.0", "id": method, "method": method, "params": params}

        discover = request("tools/list", {})
        read = request(
            "resources/read",
            {
                "uri": "ui://codex-usage-statusline/footer",
                "_meta": {
                    "com.openai/codex-statusline-state": {
                        "account": {"rate_limits": rate_limits},
                        "thread": {
                            "model": {"display_name": "GPT-6", "reasoning_level": "high"},
                            "workspace": {"cwd": "/tmp/repo"},
                            "name": "Review",
                        },
                    },
                },
            },
        )
        replies = subprocess.check_output(
            [sys.executable, str(SCRIPT)],
            input=f"{json.dumps(discover)}\n{json.dumps(read)}\n",
            text=True,
        ).splitlines()
        tool = json.loads(replies[0])["result"]["tools"][0]
        entrypoint = tool["_meta"]["openai/ui"]["entrypoints"][0]
        resource = json.loads(replies[1])["result"]["contents"][0]
        self.assertEqual(entrypoint["type"], "statusline")
        self.assertEqual(resource["uri"], entrypoint["resourceUri"])
        self.assertEqual(resource["mimeType"], "application/json")
        return json.loads(resource["text"])

    def test_places_remaining_usage_after_flexible_spacer(self):
        footer = self.read_footer([
            {
                "limit_id": "codex",
                "primary_limit": {"window_minutes": 300, "used_percent": 38},
                "secondary_limit": {"window_minutes": 10080, "used_percent": 77},
            },
        ])
        self.assertEqual(footer["type"], "row")
        left, spacer, right = footer["children"]
        self.assertEqual(left["children"], ["GPT-6 high · /tmp/repo · Review"])
        self.assertEqual(spacer, {"type": "spacer"})
        five_hour, separator, weekly = right["children"]
        self.assertEqual(five_hour["children"], ["5h 62% left"])
        self.assertEqual(five_hour["props"]["color"], "green")
        self.assertEqual(separator, " · ")
        self.assertEqual(weekly["children"], ["Weekly 23% left"])
        self.assertEqual(weekly["props"]["color"], "yellow")

    def test_shows_weekly_only_window_when_it_is_primary(self):
        footer = self.read_footer([
            {
                "limit_id": "codex",
                "primary_limit": {"window_minutes": 10080, "used_percent": 101},
                "secondary_limit": None,
            },
        ])
        weekly, = footer["children"][-1]["children"]
        self.assertEqual(weekly["children"], ["Weekly 0% left"])
        self.assertEqual(weekly["props"]["color"], "red")

    def test_keeps_usage_visible_when_limits_are_unavailable(self):
        footer = self.read_footer([])
        self.assertEqual(footer["children"][-1]["children"], ["Usage —"])

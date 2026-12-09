import json
import subprocess
import unittest
from pathlib import Path

TEMPLATE = (
    Path(__file__).parents[1]
    / "dot_gemini"
    / "antigravity-cli"
    / "modify_private_settings.json"
)
COMMAND = "~/.gemini/antigravity-cli/usage-statusline.py"


def render(live: str) -> str:
    return subprocess.run(
        ["chezmoi", "execute-template", "--with-stdin", "--file", str(TEMPLATE)],
        input=live,
        capture_output=True,
        text=True,
        check=True,
    ).stdout


class AntigravitySettingsModifyTests(unittest.TestCase):
    def assert_converged(self, live: str) -> dict:
        out = render(live)
        cfg = json.loads(out)
        status_line = cfg["statusLine"]
        self.assertIsInstance(status_line, dict)
        self.assertEqual(status_line["command"], COMMAND)
        self.assertIs(status_line["stack_with_default"], True)
        self.assertEqual(status_line.get("type", "command"), "command")
        self.assertIs(status_line.get("enabled", True), True)
        self.assertEqual(render(out), out)
        return cfg

    def test_creates_file_from_empty(self):
        cfg = self.assert_converged("")
        self.assertEqual(
            cfg["statusLine"],
            {
                "type": "command",
                "command": COMMAND,
                "stack_with_default": True,
            },
        )

    def test_preserves_unmanaged_settings_and_padding(self):
        live = json.dumps(
            {
                "$schema": "https://antigravity.google/schemas/v1/settings.json",
                "agentMode": "auto",
                "model": "Gemini 4 Neon (High)",
                "trustedWorkspaces": ["/tmp/repo"],
                "statusLine": {"padding": 1},
            }
        )
        cfg = self.assert_converged(live)
        self.assertEqual(cfg["agentMode"], "auto")
        self.assertEqual(cfg["model"], "Gemini 4 Neon (High)")
        self.assertEqual(cfg["trustedWorkspaces"], ["/tmp/repo"])
        self.assertEqual(cfg["statusLine"]["padding"], 1)

    def test_replaces_deprecated_boolean_statusline(self):
        live = json.dumps({"model": "Gemini 4 Carbon", "statusLine": True})
        cfg = self.assert_converged(live)
        self.assertEqual(cfg["model"], "Gemini 4 Carbon")

    def test_fixes_disabled_or_wrong_type_statusline(self):
        live = json.dumps(
            {
                "statusLine": {
                    "type": "command",
                    "command": COMMAND,
                    "stack_with_default": "true",
                    "enabled": False,
                }
            }
        )
        cfg = self.assert_converged(live)
        self.assertNotIn("enabled", cfg["statusLine"])

    def test_leaves_cli_normalized_file_byte_identical(self):
        live = (
            '{\n'
            '  "model": "Gemini 4 Neon (High)",\n'
            '  "statusLine": {\n'
            f'    "command": "{COMMAND}",\n'
            '    "stack_with_default": true\n'
            '  }\n'
            '}\n'
        )
        self.assertEqual(render(live), live)


if __name__ == "__main__":
    unittest.main()

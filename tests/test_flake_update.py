import importlib.util
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "flake-update.py"
SPEC = importlib.util.spec_from_file_location("flake_update", SCRIPT)
flake_update = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(flake_update)
NOW = 1_800_000_000


def lock(**inputs):
    nodes = {name: {"locked": source} for name, source in inputs.items()}
    nodes["root"] = {"inputs": {name: name for name in inputs}}
    return json.dumps({"version": 7, "root": "root", "nodes": nodes}).encode()


class CooldownTest(unittest.TestCase):
    def test_exact_seven_day_boundary(self):
        previous = lock(nixpkgs={"rev": "old"})
        candidate = lock(nixpkgs={"rev": "new", "lastModified": NOW - 7 * 86400})
        self.assertEqual(flake_update.cooldown_failures(previous, candidate, NOW), [])
        self.assertIn("cooldown ends at", flake_update.cooldown_failures(previous, candidate, NOW - 1)[0])

    def test_unchanged_and_removed_sources_need_no_timestamp(self):
        previous = lock(kept={"rev": "same"}, removed={"rev": "removed"})
        self.assertEqual(flake_update.cooldown_failures(previous, lock(kept={"rev": "same"}), NOW), [])

    def test_new_sources_fail_without_a_valid_timestamp(self):
        for source in ({"rev": "new"}, {"rev": "new", "lastModified": True}):
            with self.subTest(source=source):
                failures = flake_update.cooldown_failures(lock(), lock(added=source), NOW)
                self.assertIn("added: changed source has no valid lastModified", failures[0])

    def test_generated_candidate_is_applied_only_if_eligible(self):
        original = lock(nixpkgs={"rev": "old"})
        for age, eligible in ((0, False), (7 * 86400, True)):
            with self.subTest(age=age), tempfile.TemporaryDirectory() as temp:
                checkout = Path(temp) / "checkout"
                subprocess.run(["git", "init", "-q", checkout], check=True)
                flake_lock = checkout / "flake.lock"
                flake_lock.write_bytes(original)
                candidate = lock(nixpkgs={"rev": "new", "lastModified": NOW - age})

                def generate(command, *, cwd, check):
                    output = Path(command[-1])
                    self.assertEqual(cwd, checkout)
                    self.assertNotIn(checkout, output.parents)
                    output.write_bytes(candidate)

                git = (str(checkout).encode(), str(checkout / ".git" / "guard").encode())
                with (patch.object(flake_update, "git", side_effect=git),
                      patch.object(flake_update.time, "time", return_value=NOW),
                      patch.object(flake_update.subprocess, "run", side_effect=generate)):
                    self.assertEqual(flake_update.update(), eligible)
                self.assertEqual(flake_lock.read_bytes(), candidate if eligible else original)
                self.assertEqual(list(Path(temp).iterdir()), [checkout])


if __name__ == "__main__":
    unittest.main()

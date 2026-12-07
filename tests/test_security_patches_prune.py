import importlib.util
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "security-patches-prune.py"
SPEC = importlib.util.spec_from_file_location("security_patches_prune", SCRIPT)
prune_script = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(prune_script)

NAR_HASH = "sha256-nixpkgs"
GIT_ENV = {
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Test",
    "GIT_AUTHOR_EMAIL": "test@example.invalid",
    "GIT_COMMITTER_NAME": "Test",
    "GIT_COMMITTER_EMAIL": "test@example.invalid",
}


def entry(state, nixpkgs_version="1.0.1"):
    return {
        "state": state,
        "nixpkgsVersion": None if state == "missing" else nixpkgs_version,
        "version": "1.0.0",
        "fixedIn": ["1.0.1"],
        "advisories": ["CVE-2026-0001"],
    }


def flake_lock(nixpkgs_input="nixpkgs"):
    return json.dumps({
        "version": 7,
        "root": "root",
        "nodes": {
            "root": {"inputs": {"nixpkgs": nixpkgs_input}},
            "nixpkgs": {"locked": {"narHash": NAR_HASH}},
        },
    })


class ParseReportTest(unittest.TestCase):
    def test_accepts_a_generated_report(self):
        report = {"rev": "a" * 40, "nixpkgsNarHash": NAR_HASH,
                  "entries": {"foo": entry("fixed"), "bar": entry("missing")}}
        self.assertEqual(prune_script.parse_report(json.dumps(report)), report)

    def test_rejects_unknown_states_and_shapes(self):
        missing_version = entry("fixed") | {"nixpkgsVersion": None}
        for report in ({"rev": None, "entries": {}},
                       {"rev": 1, "nixpkgsNarHash": NAR_HASH, "entries": {}},
                       {"rev": None, "nixpkgsNarHash": None, "entries": {}},
                       {"rev": None, "nixpkgsNarHash": NAR_HASH, "entries": {"foo": entry("removed")}},
                       {"rev": None, "nixpkgsNarHash": NAR_HASH, "entries": {"foo": {"state": "fixed"}}},
                       {"rev": None, "nixpkgsNarHash": NAR_HASH,
                        "entries": {"foo": entry("fixed") | {"fixedIn": "1.0.1"}}},
                       {"rev": None, "nixpkgsNarHash": NAR_HASH, "entries": {"foo": missing_version}}):
            with self.subTest(report=report), self.assertRaises(ValueError):
                prune_script.parse_report(json.dumps(report))


class LockTest(unittest.TestCase):
    def test_reads_the_root_nixpkgs_nar_hash(self):
        self.assertEqual(prune_script.locked_nixpkgs_nar_hash(flake_lock()), NAR_HASH)

    def test_rejects_a_followed_nixpkgs(self):
        with self.assertRaisesRegex(ValueError, "follows"):
            prune_script.locked_nixpkgs_nar_hash(flake_lock(["other", "nixpkgs"]))


class PlanTest(unittest.TestCase):
    def test_only_fixed_entries_are_removed_and_drifted_ones_need_review(self):
        entries = {"b": entry("fixed"), "a": entry("fixed"), "c": entry("active", "1.0.0"),
                   "d": entry("moved", "1.0.0.1"), "e": entry("missing")}
        self.assertEqual(prune_script.plan(entries), (["a", "b"], ["d", "e"]))

    def test_commit_message_lists_each_removal(self):
        message = prune_script.commit_message({"foo": entry("fixed", "1.2.0")}, ["foo"])
        self.assertTrue(message.startswith("fix(security): drop emergency patches"))
        self.assertIn("- foo: nixpkgs 1.2.0, patches for 1.0.0, fixed in 1.0.1 (CVE-2026-0001)", message)


class PruneTest(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, GIT_ENV)
        self.env.start()
        self.addCleanup(self.env.stop)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.checkout = Path(temp.name).resolve()
        self.git("init", "--quiet", "--initial-branch=update")
        entries = self.checkout / prune_script.ENTRIES
        entries.mkdir(parents=True)
        for attr in ("foo", "bar"):
            (entries / f"{attr}.nix").write_text("{ fetchpatch }: { }\n")
        (self.checkout / "flake.lock").write_text(flake_lock())
        self.git("add", ".")
        self.git("commit", "--quiet", "--message", "initial")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.checkout, check=True,
                              capture_output=True, text=True).stdout

    def head(self):
        return self.git("rev-parse", "HEAD").strip()

    def entry_exists(self, attr):
        return (self.checkout / prune_script.ENTRIES / f"{attr}.nix").exists()

    def report(self, entries, rev=None, nar_hash=NAR_HASH):
        return {"rev": self.head() if rev is None else rev, "nixpkgsNarHash": nar_hash, "entries": entries}

    def run_prune(self, entries, dry_run=False):
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()) as stderr:
            result = prune_script.prune(self.report(entries), self.checkout, dry_run)
        return result, stderr.getvalue()

    def test_removes_fixed_entries_in_one_commit_and_checks_it_out(self):
        before = self.head()
        result, _ = self.run_prune({"foo": entry("fixed"), "bar": entry("active", "1.0.0")})
        self.assertTrue(result)
        self.assertEqual(self.git("rev-parse", "HEAD~1").strip(), before)
        changed = [line for line in self.git("show", "--name-status", "--format=", "HEAD").split("\n") if line]
        self.assertEqual(changed, ["D\tnix/security-patches/entries/foo.nix"])
        self.assertIn("- foo: nixpkgs 1.0.1", self.git("log", "-1", "--format=%B"))
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertFalse(self.entry_exists("foo"))
        self.assertTrue(self.entry_exists("bar"))

    def test_leaves_untracked_files_alone(self):
        (self.checkout / "notes.txt").write_text("untracked\n")
        self.run_prune({"foo": entry("fixed")})
        self.assertEqual(self.git("status", "--porcelain"), "?? notes.txt\n")

    def test_git_hooks_do_not_take_part(self):
        hook = self.checkout / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        result, _ = self.run_prune({"foo": entry("fixed")})
        self.assertTrue(result)
        self.assertFalse(self.entry_exists("foo"))

    def test_dry_run_changes_nothing(self):
        before = self.head()
        result, _ = self.run_prune({"foo": entry("fixed")}, dry_run=True)
        self.assertTrue(result)
        self.assertEqual(self.head(), before)
        self.assertTrue(self.entry_exists("foo"))

    def test_removes_fixed_entries_and_reports_the_ones_needing_review(self):
        result, stderr = self.run_prune({"foo": entry("fixed"), "bar": entry("moved", "1.0.0.1")})
        self.assertFalse(result)
        self.assertIn("Needs review: bar", stderr)
        self.assertFalse(self.entry_exists("foo"))
        self.assertTrue(self.entry_exists("bar"))
        self.assertEqual(self.git("status", "--porcelain"), "")

    def assert_refused(self, report, message):
        before = self.head()
        with self.assertRaisesRegex(ValueError, message):
            prune_script.prune(report, self.checkout, False)
        self.assertEqual(self.head(), before)
        self.assertTrue(self.entry_exists("foo"))
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_refuses_a_report_from_another_tree(self):
        for rev in (None, "0" * 40):
            with self.subTest(rev=rev):
                report = self.report({"foo": entry("fixed")})
                report["rev"] = rev
                self.assert_refused(report, "not HEAD")

    def test_refuses_a_report_from_another_nixpkgs(self):
        self.assert_refused(self.report({"foo": entry("fixed")}, nar_hash="sha256-other"), "flake.lock")

    def test_refuses_a_detached_head(self):
        self.git("checkout", "--quiet", "--detach")
        self.assert_refused(self.report({"foo": entry("fixed")}), "detached")

    def test_refuses_an_entry_missing_from_head(self):
        self.assert_refused(self.report({"foo": entry("fixed"), "baz": entry("fixed")}), "not in HEAD")

    def test_moves_the_branch_back_when_the_checkout_fails(self):
        lock = self.checkout / ".git" / "index.lock"
        lock.touch()
        self.addCleanup(lock.unlink, missing_ok=True)
        before = self.head()
        with self.assertRaises(subprocess.CalledProcessError):
            self.run_prune({"foo": entry("fixed")})
        lock.unlink()
        self.assertEqual(self.head(), before)
        self.assertTrue(self.entry_exists("foo"))
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_reports_a_checkout_that_slipped_in_before_the_update(self):
        self.git("branch", "other")
        git = prune_script.git

        def switch_before_read_tree(checkout, *args, **kwargs):
            if args[:2] == ("read-tree", "-m"):
                git(checkout, "checkout", "--quiet", "other")
            return git(checkout, *args, **kwargs)

        with patch.object(prune_script, "git", side_effect=switch_before_read_tree), \
                self.assertRaisesRegex(ValueError, "HEAD changed while pruning"):
            self.run_prune({"foo": entry("fixed")})
        self.assertEqual(self.git("rev-parse", "update~1").strip(), self.git("rev-parse", "other").strip())

    def test_offers_to_restore_only_files_that_head_has_and_the_index_lost(self):
        foo, bar = (str(prune_script.ENTRIES / f"{attr}.nix") for attr in ("foo", "bar"))
        self.git("checkout", "--quiet", "-b", "other")
        self.git("rm", "--quiet", "--", bar)
        self.git("commit", "--quiet", "--message", "drop bar")
        self.git("rm", "--quiet", "--cached", "--", foo)
        self.assertEqual(prune_script.deleted_from_index_but_in_head(self.checkout, [foo, bar]), [foo])

    def test_reports_files_that_could_not_be_deleted(self):
        entries = self.checkout / prune_script.ENTRIES
        entries.chmod(0o555)
        self.addCleanup(entries.chmod, 0o755)
        with self.assertRaisesRegex(ValueError, "still in the working tree"):
            self.run_prune({"foo": entry("fixed")})
        self.assertEqual(self.git("rev-parse", "update").strip(), self.head())
        self.assertNotIn("foo.nix", self.git("ls-files"))

    def test_does_not_commit_onto_a_branch_that_moved(self):
        stale = self.head()
        (self.checkout / "flake.lock").write_text(flake_lock() + "\n")
        self.git("commit", "--quiet", "--all", "--message", "concurrent update")
        moved = self.head()
        with self.assertRaises(subprocess.CalledProcessError):
            prune_script.commit_removal(self.checkout, "refs/heads/update", stale,
                                        [str(prune_script.ENTRIES / "foo.nix")], "drop foo\n")
        self.assertEqual(self.head(), moved)
        self.assertTrue(self.entry_exists("foo"))


if __name__ == "__main__":
    unittest.main()

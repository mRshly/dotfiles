import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from dotfiles_review import lockfile, packages, provenance  # noqa: E402


def commit(sha, login="known", reason="valid"):
    return {"sha": sha, "author": login and {"login": login},
            "commit": {"verification": {"verified": reason == "valid", "reason": reason}}}


def inspect(commits=(), update="ahead", branch="ahead", total=None):
    comparisons = {
        ("old", "new"): {"status": update, "commits": list(commits),
                         "total_commits": len(commits) if total is None else total},
        ("new", "main"): {"status": branch, "commits": [], "total_commits": 0},
    }
    return provenance.inspect(
        "o/r", "old", "new", "main",
        lambda repository, base, head: comparisons[base, head],
        lambda repository, author, until: (author, until) == ("known", "old"))


class ProvenanceTest(unittest.TestCase):
    def test_fast_forward_on_the_branch_raises_nothing(self):
        self.assertEqual(inspect([commit("a")]), {
            "history_rewritten": False, "on_tracked_branch": True, "commits": 1,
            "unverified": [], "without_github_account": [], "first_time_authors": []})

    def test_detects_rewritten_history(self):
        for status in ("diverged", "behind"):
            with self.subTest(status):
                self.assertTrue(inspect(update=status)["history_rewritten"])

    def test_detects_a_commit_that_is_not_on_the_branch(self):
        for status in ("diverged", "behind"):
            with self.subTest(status):
                self.assertFalse(inspect(branch=status)["on_tracked_branch"])

    def test_branch_tip_is_on_the_branch(self):
        self.assertTrue(inspect(branch="identical")["on_tracked_branch"])

    def test_reports_unverified_commits_and_unfamiliar_authors(self):
        facts = inspect([commit("a", reason="unsigned"), commit("b", login="new"), commit("c", login=None)])
        self.assertEqual(facts["unverified"], [{"sha": "a", "reason": "unsigned"}])
        self.assertEqual(facts["first_time_authors"], ["new"])
        self.assertEqual(facts["without_github_account"], ["c"])

    def test_partial_commit_list_is_reported_as_incomplete(self):
        facts = inspect([commit("a")], total=3000)
        self.assertIn("incomplete", facts)
        self.assertNotIn("unverified", facts)


class LockfileTest(unittest.TestCase):
    def test_direct_inputs_skip_follows(self):
        lock = json.dumps({"nodes": {"root": {"inputs": {"a": "a", "b": ["a", "b"]}}, "a": {"locked": {}}}})
        self.assertEqual(lockfile.direct_inputs(lock), {"a": {"locked": {}}})

    def test_tracked_branch_defaults_to_the_repository_default(self):
        self.assertEqual(lockfile.tracked_branch({"original": {}}), "HEAD")
        self.assertEqual(lockfile.tracked_branch({"original": {"ref": "master"}}), "master")

    def test_same_source_requires_the_same_github_repository(self):
        def node(owner, kind="github"):
            return {"locked": {"type": kind, "owner": owner, "repo": "r"}}

        self.assertTrue(lockfile.same_source(node("a"), node("a")))
        self.assertFalse(lockfile.same_source(node("a"), node("b")))
        self.assertFalse(lockfile.same_source(node("a", "gitlab"), node("a", "gitlab")))


class PackagesTest(unittest.TestCase):
    def releases_between(self, tags, before, after):
        releases, incomplete = packages.releases_between([{"tag_name": tag} for tag in tags], before, after)
        return [release["tag_name"] for release in releases], incomplete

    def test_releases_after_the_old_version_up_to_the_new_one(self):
        for tags in (["1.3", "1.2", "1.1", "1.0"], ["v1.3", "v1.2", "v1.1", "v1.0"],
                     ["bun-v1.3", "bun-v1.2", "bun-v1.1", "bun-v1.0"]):
            with self.subTest(tags[0]):
                self.assertEqual(self.releases_between(tags, "1.0", "1.2"), (tags[1:3], None))

    def test_does_not_match_a_longer_version(self):
        releases, incomplete = self.releases_between(["11.2", "0.1.2"], "1.0", "1.2")
        self.assertEqual(releases, [])
        self.assertIn("1.2", incomplete)

    def test_missing_old_release_is_reported(self):
        releases, incomplete = self.releases_between(["v1.3", "v1.2"], "1.0", "1.3")
        self.assertEqual(releases, ["v1.3"])
        self.assertIn("1.0", incomplete)

    def test_changed_and_unmatched(self):
        old = {"a": {"version": "1"}, "b": {"version": "1"}, "gone": {"version": "1"}}
        new = {"a": {"version": "2"}, "b": {"version": "1"}, "new": {"version": "1"}}
        self.assertEqual(packages.changed(old, new), ["a"])
        self.assertEqual(packages.unmatched(old, new), ["gone", "new"])

    def test_nix_string_does_not_interpolate(self):
        self.assertEqual(packages.nix_string('"${x}"\n'), '"\\"\\${x}\\"\\n"')


if __name__ == "__main__":
    unittest.main()

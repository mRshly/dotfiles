import hashlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from flake_cooldown import lockfile, policy  # noqa: E402
from flake_cooldown.lockfile import GitHubSource  # noqa: E402
from flake_cooldown.policy import BranchTip  # noqa: E402

NOW = 1_800_000_000
DAY = 86400
WEEK = policy.COOLDOWN_SECONDS
NIXPKGS = {"owner": "NixOS", "repo": "nixpkgs", "ref": "nixpkgs-unstable", "type": "github"}
DARWIN = {"owner": "nix-darwin", "repo": "nix-darwin", "type": "github"}


def sha(label):
    return hashlib.sha1(label.encode()).hexdigest()


def locked(original, label, modified):
    return {"lastModified": modified, "narHash": f"sha256-{label}", "owner": original["owner"],
            "repo": original["repo"], "rev": sha(label), "type": "github"}


def lock(direct, indirect=None):
    nodes = {name: {"locked": locked(original, label, modified), "original": original}
             for name, (original, label, modified) in {**direct, **(indirect or {})}.items()}
    nodes["root"] = {"inputs": {name: name for name in direct}}
    return lockfile.serialize({"nodes": nodes, "root": "root", "version": 7})


def edit(contents, change):
    data = json.loads(contents)
    change(data["nodes"])
    return lockfile.serialize(data)


def history(*tips):
    return lambda source: iter(tips)


def tip(label, age, kind="push"):
    return BranchTip(sha(label), NOW - age, kind)


class LockfileTest(unittest.TestCase):
    def test_serialize_reproduces_the_repository_lock(self):
        contents = (ROOT / "flake.lock").read_bytes()
        self.assertEqual(lockfile.serialize(lockfile.parse(contents)), contents)

    def test_with_locked_changes_only_the_named_node(self):
        before = lock({"nixpkgs": (NIXPKGS, "old", NOW - 9 * DAY), "nix-darwin": (DARWIN, "d", NOW)})
        replacement = locked(NIXPKGS, "new", NOW - 8 * DAY)
        after = json.loads(lockfile.with_locked(before, {"nixpkgs": replacement}))
        expected = json.loads(before)
        expected["nodes"]["nixpkgs"]["locked"] = replacement
        self.assertEqual(after, expected)

    def test_follows_are_not_direct_inputs(self):
        contents = json.loads(lock({"nixpkgs": (NIXPKGS, "a", NOW)}))
        contents["nodes"]["root"]["inputs"]["alias"] = ["nixpkgs"]
        self.assertEqual(lockfile.direct_input_keys(contents), {"nixpkgs": "nixpkgs"})

    def test_pinned_or_non_github_sources_are_rejected(self):
        for original in ({**NIXPKGS, "rev": "abc"}, {"type": "git", "url": "https://example.com/x"}):
            with self.subTest(original=original), self.assertRaises(ValueError):
                lockfile.github_source(original)

    def test_locked_must_be_exactly_the_requested_github_revision(self):
        source = GitHubSource("NixOS", "nixpkgs", None)
        good = locked(NIXPKGS, "abc", NOW)
        self.assertEqual(lockfile.validate_github_locked(good, source, sha("abc")), good)
        cases = [({**good, "rev": sha("other")}, sha("abc")), ({**good, "rev": "abc"}, "abc")]
        cases += [(bad, sha("abc")) for bad in ({**good, "lastModified": 0}, {**good, "host": "x.example"},
                                                {**good, "type": "gitlab"}, {**good, "narHash": ""})]
        for bad, rev in cases:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                lockfile.validate_github_locked(bad, source, rev)


class TipSelectionTest(unittest.TestCase):
    def test_eligible_tip_is_the_newest_tip_at_or_before_the_cutoff(self):
        tips = [tip("c", DAY), tip("b", WEEK), tip("a", 2 * WEEK)]
        self.assertEqual(policy.eligible_tip(iter(tips), sha("a"), NOW - WEEK).rev, sha("b"))

    def test_eligible_tip_keeps_a_lock_that_became_tip_after_the_cutoff(self):
        tips = [tip("emergency", DAY), tip("b", WEEK)]
        self.assertIsNone(policy.eligible_tip(iter(tips), sha("emergency"), NOW - WEEK))

    def test_eligible_tip_fails_when_history_is_too_short_or_the_branch_was_deleted(self):
        with self.assertRaises(LookupError):
            policy.eligible_tip(iter([tip("c", DAY)]), sha("a"), NOW - WEEK)
        with self.assertRaises(ValueError):
            policy.eligible_tip(iter([tip("gone", 8 * DAY, policy.BRANCH_DELETION)]), sha("a"), NOW - WEEK)

    def test_eligible_tip_fails_when_the_branch_is_deleted_now(self):
        tips = [BranchTip("0" * 40, NOW - 2 * DAY, policy.BRANCH_DELETION), tip("b", 8 * DAY)]
        with self.assertRaises(ValueError):
            policy.eligible_tip(iter(tips), sha("a"), NOW - WEEK)

    def test_became_tip_by_requires_a_record_at_or_before_the_cutoff(self):
        tips = [tip("new", DAY), tip("old", WEEK)]
        self.assertTrue(policy.became_tip_by(iter(tips), sha("old"), NOW - WEEK, 0))
        self.assertFalse(policy.became_tip_by(iter(tips), sha("old"), NOW - WEEK - 1, 0))
        self.assertFalse(policy.became_tip_by(iter(tips), sha("new"), NOW - WEEK, 0))

    def test_became_tip_by_ignores_branch_deletions(self):
        deleted = BranchTip("0" * 40, NOW - 8 * DAY, policy.BRANCH_DELETION)
        self.assertFalse(policy.became_tip_by(iter([deleted]), "0" * 40, NOW - WEEK, 0))

    def test_became_tip_by_stops_before_the_commit_existed(self):
        def tips():
            yield tip("other", 8 * DAY)
            raise AssertionError("read past the commit date")
        self.assertFalse(policy.became_tip_by(tips(), sha("rev"), NOW - WEEK, NOW - 7 * DAY))


class EligibleUpdatesTest(unittest.TestCase):
    def prefetch(self, source, rev):
        label = {sha(label): label for label in self.modified}[rev]
        return locked({"owner": source.owner, "repo": source.repo}, label, self.modified[label])

    def test_moves_inputs_to_the_cutoff_tip_unless_the_lock_is_newer_on_the_branch(self):
        self.modified = {"eligible": NOW - 30 * DAY, "older": NOW - 30 * DAY}
        contents = lock({"nixpkgs": (NIXPKGS, "current", NOW - 20 * DAY),
                         "nix-darwin": (DARWIN, "emergency", NOW - 2 * DAY)})
        tips = {"nixpkgs": [tip("fresh", DAY), tip("eligible", 8 * DAY), tip("current", 20 * DAY)],
                "nix-darwin": [tip("emergency", DAY), tip("older", 8 * DAY)]}
        updates = policy.eligible_updates(contents, lambda source: iter(tips[source.repo]),
                                          self.prefetch, NOW)
        self.assertEqual([(u.name, u.before["rev"], u.after["rev"]) for u in updates],
                         [("nixpkgs", sha("current"), sha("eligible"))])

    def test_an_input_already_at_the_tip_is_left_alone(self):
        contents = lock({"nixpkgs": (NIXPKGS, "eligible", NOW - 9 * DAY)})
        prefetch = lambda source, rev: self.fail("prefetched an unchanged input")  # noqa: E731
        self.assertEqual(policy.eligible_updates(contents, history(tip("eligible", 8 * DAY)),
                                                 prefetch, NOW), [])


class CooldownCheckTest(unittest.TestCase):
    base = lock({"nixpkgs": (NIXPKGS, "old", NOW - 30 * DAY)}, {"nixpkgs_2": (NIXPKGS, "x", NOW - 30 * DAY)})
    candidate = lock({"nixpkgs": (NIXPKGS, "new", NOW - 9 * DAY)}, {"nixpkgs_2": (NIXPKGS, "x", NOW - 30 * DAY)})

    def failures(self, candidate, *tips):
        return policy.cooldown_failures(self.base, candidate, history(*tips), NOW)

    def test_a_revision_that_became_tip_seven_days_ago_passes(self):
        self.assertEqual(self.failures(self.candidate, tip("new", WEEK)), [])
        self.assertIn("did not become the branch tip", self.failures(self.candidate, tip("new", WEEK - 1))[0])

    def test_unchanged_inputs_need_no_history(self):
        self.assertEqual(self.failures(self.base), [])

    def test_structural_and_locked_source_changes_fail(self):
        def set_locked(key, field, value):
            return lambda nodes: nodes[key]["locked"].__setitem__(field, value)

        def set_node(key, field, value):
            return lambda nodes: nodes[key].__setitem__(field, value)

        cases = {
            "indirect": edit(self.base, set_locked("nixpkgs_2", "rev", sha("y"))),
            "repointed original, same locked": edit(self.base, set_node("nixpkgs", "original",
                                                                        {**NIXPKGS, "owner": "someone"})),
            "node inputs": edit(self.base, set_node("nixpkgs", "inputs", {"extra": ["nixpkgs_2"]})),
            "locked host": edit(self.candidate, set_locked("nixpkgs", "host", "attacker.example")),
            "locked owner": edit(self.candidate, set_locked("nixpkgs", "owner", "someone")),
            "locked type": edit(self.candidate, set_locked("nixpkgs", "type", "gitlab")),
            "root follows": edit(self.base, lambda nodes: nodes["root"]["inputs"].__setitem__("alias", ["nixpkgs"])),
            "removed node": edit(self.base, lambda nodes: nodes.pop("nixpkgs_2")),
            "added": lock({"nixpkgs": (NIXPKGS, "old", NOW - 30 * DAY), "nix-darwin": (DARWIN, "d", NOW - 9 * DAY)},
                          {"nixpkgs_2": (NIXPKGS, "x", NOW - 30 * DAY)}),
        }
        for name, candidate in cases.items():
            with self.subTest(name):
                self.assertEqual(len(self.failures(candidate, tip("new", WEEK), tip("y", WEEK))), 1)


if __name__ == "__main__":
    unittest.main()

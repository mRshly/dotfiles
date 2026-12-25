import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from dotfiles_review import hidden, lockfile, packages, provenance  # noqa: E402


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


class HiddenCharactersTest(unittest.TestCase):
    def suspicious(self, text):
        return [finding["code_points"] for finding in hidden.inspect_text(text)["suspicious"]]

    def test_plain_text_raises_nothing(self):
        self.assertEqual(hidden.inspect_text("+ 日本語 = \"é\"\tx\r\n"), {"suspicious": [], "private_use": 0})

    def test_detects_characters_that_a_reader_cannot_see(self):
        for name, character in {
            "zero width space": "\u200b", "right-to-left override": "\u202e", "tag letter": "\U000e0041",
            "word joiner": "\u2060", "byte order mark": "\ufeff", "hangul filler": "\u3164",
            "soft hyphen": "\u00ad", "grapheme joiner": "\u034f", "blank braille": "\u2800",
            "escape": "\x1b", "line separator": "\u2028", "supplementary selector": "\U000e0100",
        }.items():
            with self.subTest(name):
                self.assertEqual(self.suspicious(f"a{character}b"), [{f"U+{ord(character):04X}": 1}])

    def test_reports_line_numbers_without_the_characters(self):
        findings = hidden.inspect_text("ok\na\u200bb\u200b\u2060\n")
        self.assertEqual(findings["suspicious"], [{"line": 2, "code_points": {"U+200B": 2, "U+2060": 1}}])

    def test_carriage_return_is_only_allowed_at_the_end_of_a_line(self):
        self.assertEqual(self.suspicious("shown\rhidden\n"), [{"U+000D": 1}])

    def test_emoji_sequences_raise_nothing(self):
        for emoji in ("⚠\ufe0f", "ℹ\ufe0f", "1\ufe0f\u20e3", "👨\u200d💻", "👩🏽\u200d💻", "❤\ufe0f\u200d🔥"):
            with self.subTest(emoji):
                self.assertEqual(self.suspicious(f"see {emoji} here"), [])

    def test_selectors_and_joiners_outside_emoji_are_suspicious(self):
        for text, code_points in (
            ("a\ufe0fb", {"U+FE0F": 1}), ("⚠\ufe0f\ufe0e", {"U+FE0E": 1}),
            ("⚠\ufe01", {"U+FE01": 1}), ("a\u200db", {"U+200D": 1}), ("👨\u200d", {"U+200D": 1}),
        ):
            with self.subTest(ascii(text)):
                self.assertEqual(self.suspicious(text), [code_points])

    def test_persian_spelling_raises_nothing(self):
        self.assertEqual(self.suspicious("می\u200cتوان"), [])

    def test_non_joiner_outside_arabic_script_is_suspicious(self):
        for text in ("a\u200cb", "می\u200c", "می\u200c\u200cتوان"):
            with self.subTest(ascii(text)):
                self.assertTrue(self.suspicious(text))

    def test_colored_text_raises_nothing(self):
        self.assertEqual(self.suspicious('echo "\x1b[1;31mwarning\x1b[0m \x1b[m"'), [])

    def test_escape_sequences_that_can_hide_text_are_suspicious(self):
        for sequence in ("[8m", "[1;8m", "[30m", "[31;41m", "[2K", "[1A", "]0;title\x07"):
            with self.subTest(sequence):
                self.assertTrue(self.suspicious(f"\x1b{sequence}text"))

    def test_private_use_characters_are_counted(self):
        self.assertEqual(hidden.inspect_text("\ue749 \U000f0ec0"), {"suspicious": [], "private_use": 2})

    def test_report_covers_nested_files_and_bytes_that_are_not_utf8(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "nixpkgs").mkdir()
            (root / "clean.diff").write_text("ok")
            (root / "nixpkgs" / "a.diff").write_text("x\u200b")
            (root / "raw.diff").write_bytes(b"\xff")
            self.assertEqual(hidden.report(root), {
                "suspicious": [
                    {"file": "nixpkgs/a.diff", "line": 1, "code_points": {"U+200B": 1}},
                    {"file": "raw.diff", "line": 1, "code_points": {"U+FFFD": 1}},
                ],
                "private_use": {},
            })


if __name__ == "__main__":
    unittest.main()

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


ENTRIES = Path("nix/security-patches/entries")
STATES = {"active", "fixed", "moved", "missing"}
REVIEW_STATES = {"moved", "missing"}
REFLOG_MESSAGE = "prune-security-patches: drop emergency patches that nixpkgs fixes"


def is_string_list(value):
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def parse_report(text):
    report = json.loads(text)
    if not isinstance(report, dict) or set(report) != {"rev", "nixpkgsNarHash", "entries"}:
        raise ValueError("expected a report with exactly rev, nixpkgsNarHash and entries")
    if report["rev"] is not None and not isinstance(report["rev"], str):
        raise ValueError("report rev must be a string or null")
    if not isinstance(report["nixpkgsNarHash"], str):
        raise ValueError("report nixpkgsNarHash must be a string")
    if not isinstance(report["entries"], dict):
        raise ValueError("report entries must be an object")
    for attr, entry in report["entries"].items():
        if not isinstance(entry, dict) or entry.get("state") not in STATES:
            raise ValueError(f"{attr}: unexpected entry {entry!r}")
        if not isinstance(entry.get("version"), str) or not is_string_list(entry.get("fixedIn")) \
                or not entry["fixedIn"] or not is_string_list(entry.get("advisories")):
            raise ValueError(f"{attr}: entry lacks version, fixedIn or advisories")
        if (entry.get("nixpkgsVersion") is None) != (entry["state"] == "missing") \
                or not isinstance(entry.get("nixpkgsVersion"), (str, type(None))):
            raise ValueError(f"{attr}: nixpkgsVersion does not match the state")
    return report


def locked_nixpkgs_nar_hash(lock_text):
    lock = json.loads(lock_text)
    nodes = lock["nodes"]
    node = nodes[lock["root"]]["inputs"]["nixpkgs"]
    if not isinstance(node, str):
        raise ValueError("flake.lock: the root nixpkgs input must be a locked node, not a follows path")
    return nodes[node]["locked"]["narHash"]


def plan(entries):
    removable = sorted(attr for attr, entry in entries.items() if entry["state"] == "fixed")
    review = sorted(attr for attr, entry in entries.items() if entry["state"] in REVIEW_STATES)
    return removable, review


def describe(attr, entry):
    advisories = ", ".join(entry["advisories"])
    if entry["state"] == "missing":
        return f"{attr}: nixpkgs has no readable version for this attribute ({advisories})"
    return (f"{attr}: nixpkgs {entry['nixpkgsVersion']}, patches for {entry['version']}, "
            f"fixed in {', '.join(entry['fixedIn'])} ({advisories})")


def commit_message(entries, removable):
    lines = ["fix(security): drop emergency patches that nixpkgs now fixes", ""]
    lines += [f"- {describe(attr, entries[attr])}" for attr in removable]
    return "\n".join(lines) + "\n"


def git(checkout, *args, env=None, stdin=None):
    return subprocess.run(["git", *args], cwd=checkout, env=env, input=stdin, check=True,
                          capture_output=True, text=True).stdout


def signing_flags(checkout):
    configured = subprocess.run(["git", "config", "--type=bool", "commit.gpgsign"], cwd=checkout,
                                capture_output=True, text=True).stdout.strip()
    return ["-S"] if configured == "true" else []


def commit_removal(checkout, branch, head, paths, message):
    """Commit the removal on top of head and move branch only if it still points at head.

    The tree is built in a private index, so the user's index and working tree play no
    part and commit hooks such as pre-commit do not run. A concurrent change to branch
    makes update-ref fail instead of committing onto a different parent.
    """
    with tempfile.TemporaryDirectory(prefix="prune-security-patches-") as temp:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(temp) / "index")}
        git(checkout, "read-tree", head, env=env)
        git(checkout, "rm", "--cached", "--quiet", "--", *paths, env=env)
        tree = git(checkout, "write-tree", env=env).strip()
    commit = git(checkout, "commit-tree", *signing_flags(checkout), tree, "-p", head, "-F", "-",
                 stdin=message).strip()
    git(checkout, "update-ref", "-m", REFLOG_MESSAGE, branch, commit, head)
    return commit


def current_branch(checkout):
    return subprocess.run(["git", "symbolic-ref", "--quiet", "HEAD"], cwd=checkout,
                          capture_output=True, text=True).stdout.strip()


def deleted_from_index_but_in_head(checkout, paths):
    return [path for path in paths
            if git(checkout, "ls-tree", "--name-only", "HEAD", "--", path).strip()
            and not git(checkout, "ls-files", "--", path).strip()]


def check_out(checkout, branch, head, commit, paths):
    """Bring the index and working tree to commit, or move branch back to head.

    Git cannot lock HEAD, the index and the branch together, so another Git command in
    the same checkout can still slip in; the checks afterwards catch what they can.
    """
    if current_branch(checkout) != branch:
        raise ValueError(f"{branch} now has {commit}, but HEAD moved to another branch; "
                         "check that branch out to see the removal")
    try:
        git(checkout, "read-tree", "-m", "-u", head, commit)
    except subprocess.CalledProcessError:
        git(checkout, "update-ref", "-m", "prune-security-patches: undo after a failed checkout",
            branch, head, commit)
        raise
    if current_branch(checkout) != branch or git(checkout, "rev-parse", "HEAD").strip() != commit:
        restorable = deleted_from_index_but_in_head(checkout, paths)
        restore = (f"Restore them with: git restore --source=HEAD --staged --worktree -- {' '.join(restorable)}"
                   if restorable else "No file of the current HEAD was removed.")
        raise ValueError(f"HEAD changed while pruning; {branch} has {commit}. {restore}")
    # read-tree only warns and exits 0 when it cannot unlink a file.
    left = [path for path in paths if os.path.lexists(checkout / path)]
    if left:
        raise ValueError(f"{branch} has {commit} and its index no longer tracks {', '.join(left)}, "
                         "but the files are still in the working tree; delete them by hand")


def prune(report, checkout, dry_run):
    branch = current_branch(checkout)
    if not branch:
        raise ValueError("HEAD is detached; check out the update branch first")
    head = git(checkout, "rev-parse", "HEAD").strip()
    if report["rev"] != head:
        raise ValueError("the evaluated flake is not HEAD; commit or stash local changes, "
                         "then run nix run .#prune-security-patches again")
    if report["nixpkgsNarHash"] != locked_nixpkgs_nar_hash(git(checkout, "show", f"{head}:flake.lock")):
        raise ValueError("the evaluated nixpkgs is not the one in flake.lock; "
                         "run without --override-input or --reference-lock-file")

    entries = report["entries"]
    removable, review = plan(entries)
    paths = [str(ENTRIES / f"{attr}.nix") for attr in removable]
    for path in paths:
        if not git(checkout, "ls-tree", "--name-only", head, "--", path).strip():
            raise ValueError(f"{path} is not in HEAD")

    for attr in removable:
        print(f"{'Would remove' if dry_run else 'Removing'} {describe(attr, entries[attr])}")
    if paths and not dry_run:
        commit = commit_removal(checkout, branch, head, paths, commit_message(entries, removable))
        check_out(checkout, branch, head, commit, paths)
        print(f"Committed {commit[:12]}. Build it, then push it to the update branch.")
    if not removable:
        print("No emergency patch is fixed in the pinned nixpkgs.")

    for attr in review:
        print(f"Needs review: {describe(attr, entries[attr])}", file=sys.stderr)
    return not review


def main():
    parser = argparse.ArgumentParser(
        description="Remove emergency security patches that the pinned nixpkgs already fixes")
    parser.add_argument("report", type=Path, help="status report generated by the flake")
    parser.add_argument("--dry-run", action="store_true", help="list the removals without committing")
    args = parser.parse_args()
    try:
        checkout = Path(subprocess.run(["git", "rev-parse", "--show-toplevel"], check=True,
                                       capture_output=True, text=True).stdout.rstrip("\n"))
        report = parse_report(args.report.read_text())
        return 0 if prune(report, checkout, args.dry_run) else 1
    except (KeyError, OSError, TypeError, ValueError, subprocess.CalledProcessError) as error:
        detail = getattr(error, "stderr", None) or error
        print(f"prune-security-patches failed: {detail}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

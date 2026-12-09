import argparse
import fcntl
import re
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .branch_history import branch_tips
from .lockfile import with_locked
from .nix import prefetch, verify_lock
from .policy import cooldown_failures, eligible_updates
from .report import describe, markdown


def git(*args):
    return subprocess.check_output(["git", *args]).decode().rstrip("\n")


def commit_sha(value):
    if not re.fullmatch(r"[0-9a-fA-F]{40}", value):
        raise argparse.ArgumentTypeError("expected a full 40-digit Git commit SHA")
    return value.lower()


def update(output=None, summary=None):
    checkout = Path(git("rev-parse", "--show-toplevel"))
    guard = Path(git("rev-parse", "--path-format=absolute", "--git-path", "dotfiles-flake-update.lock"))
    lock = checkout / "flake.lock"
    with guard.open("a") as guard_file:
        fcntl.flock(guard_file, fcntl.LOCK_EX)
        original = lock.read_bytes()
        now = int(time.time())
        updates = eligible_updates(original, branch_tips, prefetch, now)
        for item in updates:
            print(describe(item))
        # A sibling directory stays outside Git and on the same filesystem.
        with tempfile.TemporaryDirectory(prefix=".flake-update-", dir=checkout.parent) as temp:
            candidate = Path(temp) / "flake.lock"
            candidate.write_bytes(with_locked(original, {item.key: item.after for item in updates}))
            verify_lock(checkout, candidate)
            if summary is not None:
                summary.write_text(markdown(updates, now))
            if output is not None:
                output.write_bytes(candidate.read_bytes())
                return
            if lock.read_bytes() != original:
                raise ValueError("flake.lock changed during the update; rerun the command")
            if updates:
                candidate.chmod(stat.S_IMODE(lock.stat().st_mode))
                candidate.replace(lock)
                print("Updated flake.lock.")
            else:
                print("flake.lock is already up to date.")


def check(base, head):
    failures = cooldown_failures(git("show", f"{base}:flake.lock"), git("show", f"{head}:flake.lock"),
                                 branch_tips, int(time.time()))
    if failures:
        print("Flake update blocked:", file=sys.stderr)
        for failure in failures:
            print(f"  {failure}", file=sys.stderr)
        return False
    print("Flake lock passed the seven-day cooldown check.")
    return True


def main():
    parser = argparse.ArgumentParser(description="Apply the flake lock update cooldown")
    subcommands = parser.add_subparsers(dest="command", required=True)
    update_parser = subcommands.add_parser("update", help="lock each input to its newest eligible revision")
    update_parser.add_argument("--output-lock-file", type=Path, help="write the result here instead")
    update_parser.add_argument("--summary-file", type=Path, help="write a Markdown summary here")
    check_parser = subcommands.add_parser("check", help="compare the lockfiles of two Git commits")
    check_parser.add_argument("base", type=commit_sha)
    check_parser.add_argument("head", type=commit_sha)
    args = parser.parse_args()
    try:
        if args.command == "update":
            update(args.output_lock_file, args.summary_file)
            return 0
        return 0 if check(args.base, args.head) else 1
    except (LookupError, OSError, TypeError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Flake update failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

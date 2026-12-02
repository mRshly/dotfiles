import argparse
import fcntl
import json
import re
import stat
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path


COOLDOWN_SECONDS = 7 * 24 * 60 * 60


def locked_inputs(contents):
    lock = json.loads(contents)
    nodes = lock["nodes"]
    root = lock["root"]
    if lock["version"] != 7 or root not in nodes:
        raise ValueError("expected a version 7 flake.lock with a root node")
    inputs = {}
    for name, node in nodes.items():
        if name == root:
            continue
        source = node.get("locked")
        if not isinstance(source, dict):
            raise ValueError(f"flake.lock node {name!r} has no locked source")
        inputs[name] = source
    return inputs


def cooldown_failures(previous, candidate, now):
    before = locked_inputs(previous)
    failures = []
    for name, source in locked_inputs(candidate).items():
        if source == before.get(name):
            continue
        modified = source.get("lastModified")
        if type(modified) is not int or modified <= 0:
            failures.append(f"{name}: changed source has no valid lastModified timestamp")
            continue
        eligible = modified + COOLDOWN_SECONDS
        if now < eligible:
            try:
                deadline = datetime.fromtimestamp(eligible, timezone.utc).isoformat()
            except (OverflowError, OSError, ValueError):
                failures.append(f"{name}: lastModified timestamp is out of range")
            else:
                failures.append(f"{name}: seven-day cooldown ends at {deadline}")
    return failures


def check_cooldown(previous, candidate):
    failures = cooldown_failures(previous, candidate, int(time.time()))
    if failures:
        print("Flake update blocked:", file=sys.stderr)
        for failure in failures:
            print(f"  {failure}", file=sys.stderr)
    else:
        print("Flake lock passed the seven-day cooldown check.")
    return not failures


def git(*args):
    return subprocess.check_output(["git", *args])


def commit_sha(value):
    if not re.fullmatch(r"[0-9a-fA-F]{40}", value):
        raise argparse.ArgumentTypeError("expected a full 40-digit Git commit SHA")
    return value.lower()


def update():
    checkout = Path(git("rev-parse", "--show-toplevel").decode().rstrip("\n"))
    guard = Path(git("rev-parse", "--path-format=absolute", "--git-path",
                     "dotfiles-flake-update.lock").decode().rstrip("\n"))
    lock = checkout / "flake.lock"
    with guard.open("a") as guard_file:
        fcntl.flock(guard_file, fcntl.LOCK_EX)
        original = lock.read_bytes()
        # A sibling directory stays outside Git and on the same filesystem.
        with tempfile.TemporaryDirectory(prefix=".flake-update-", dir=checkout.parent) as temp:
            candidate = Path(temp) / "flake.lock"
            subprocess.run(["nix", "flake", "update", "--output-lock-file", str(candidate)],
                           cwd=checkout, check=True)
            updated = candidate.read_bytes()
            if not check_cooldown(original, updated):
                return False
            if lock.read_bytes() != original:
                raise ValueError("flake.lock changed during the update; rerun the command")
            if original != updated:
                candidate.chmod(stat.S_IMODE(lock.stat().st_mode))
                candidate.replace(lock)
                print("Updated flake.lock.")
            else:
                print("flake.lock is already up to date.")
    return True


def main():
    parser = argparse.ArgumentParser(description="Apply the flake lock update cooldown")
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("update", help="generate and apply an eligible flake.lock")
    check = subcommands.add_parser("check", help="compare the lockfiles of two Git commits")
    check.add_argument("base", type=commit_sha)
    check.add_argument("head", type=commit_sha)
    args = parser.parse_args()
    try:
        if args.command == "update":
            return 0 if update() else 1
        return 0 if check_cooldown(git("show", f"{args.base}:flake.lock"),
                                   git("show", f"{args.head}:flake.lock")) else 1
    except (AttributeError, KeyError, OSError, TypeError, ValueError,
            subprocess.CalledProcessError) as error:
        print(f"Flake update check failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

import json
import re
from dataclasses import dataclass

LOCK_VERSION = 7
LOCKED_GITHUB_KEYS = frozenset({"lastModified", "narHash", "owner", "repo", "rev", "type"})
FULL_SHA = re.compile(r"[0-9a-f]{40}")


@dataclass(frozen=True)
class GitHubSource:
    owner: str
    repo: str
    ref: str | None


def parse(contents):
    lock = json.loads(contents)
    if lock.get("version") != LOCK_VERSION or lock.get("root") not in lock.get("nodes", {}):
        raise ValueError(f"expected a version {LOCK_VERSION} flake.lock with a root node")
    return lock


def serialize(lock):
    return (json.dumps(lock, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()


def input_nodes(lock):
    root = lock["root"]
    return {key: node for key, node in lock["nodes"].items() if key != root}


def direct_input_keys(lock):
    references = lock["nodes"][lock["root"]].get("inputs", {})
    return {name: key for name, key in references.items() if isinstance(key, str)}


def github_source(original):
    if original.get("type") != "github" or "rev" in original:
        raise ValueError(f"only unpinned github inputs are supported, got {original}")
    return GitHubSource(original["owner"], original["repo"], original.get("ref"))


def validate_github_locked(locked, source, rev):
    if set(locked) != LOCKED_GITHUB_KEYS or locked["type"] != "github":
        raise ValueError(f"expected exactly the github locked fields, got {locked}")
    if (locked["owner"], locked["repo"], locked["rev"]) != (source.owner, source.repo, rev):
        raise ValueError(f"locked source {locked} does not match {source} at {rev}")
    if not isinstance(rev, str) or not FULL_SHA.fullmatch(rev):
        raise ValueError(f"locked rev {rev!r} is not a full commit SHA")
    if not isinstance(locked["narHash"], str) or not locked["narHash"]:
        raise ValueError(f"locked source {locked} has no narHash")
    if type(locked["lastModified"]) is not int or locked["lastModified"] <= 0:
        raise ValueError(f"locked source {locked} has no valid lastModified")
    return locked


def with_locked(contents, replacements):
    lock = parse(contents)
    nodes = input_nodes(lock)
    for key, locked in replacements.items():
        if key not in nodes:
            raise KeyError(f"flake.lock has no node {key!r}")
        nodes[key]["locked"] = locked
    return serialize(lock)

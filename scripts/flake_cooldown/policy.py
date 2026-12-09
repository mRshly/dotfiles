from dataclasses import dataclass
from datetime import datetime, timezone

from .lockfile import direct_input_keys, github_source, input_nodes, parse

COOLDOWN_SECONDS = 7 * 24 * 60 * 60
CLOCK_SKEW_SECONDS = 24 * 60 * 60
BRANCH_DELETION = "branch_deletion"


@dataclass(frozen=True)
class BranchTip:
    rev: str
    at: int
    kind: str


@dataclass(frozen=True)
class Update:
    name: str
    key: str
    before: dict
    after: dict
    tip: BranchTip


def utc(timestamp):
    return datetime.fromtimestamp(timestamp, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def tip_at(tips, cutoff):
    for tip in tips:
        if tip.at <= cutoff:
            if tip.kind == BRANCH_DELETION:
                raise ValueError(f"the branch was deleted at {utc(tip.at)}")
            return tip
    raise LookupError(f"branch history does not reach back to {utc(cutoff)}")


def became_tip_by(tips, rev, cutoff, not_before):
    for tip in tips:
        if tip.at < not_before:
            return False
        if tip.rev == rev and tip.at <= cutoff:
            return True
    return False


def eligible_updates(contents, tips_for, prefetch, now):
    lock = parse(contents)
    nodes = input_nodes(lock)
    updates = []
    for name, key in sorted(direct_input_keys(lock).items()):
        node = nodes[key]
        source = github_source(node["original"])
        tip = tip_at(tips_for(source), now - COOLDOWN_SECONDS)
        if tip.rev == node["locked"].get("rev"):
            continue
        locked = prefetch(source, tip.rev)
        if locked["lastModified"] <= node["locked"].get("lastModified", 0):
            continue
        updates.append(Update(name, key, node["locked"], locked, tip))
    return updates


def cooldown_failures(previous, candidate, tips_for, now):
    before = parse(previous)
    after = parse(candidate)
    before_nodes = input_nodes(before)
    direct = {key: name for name, key in direct_input_keys(after).items()}
    cutoff = now - COOLDOWN_SECONDS
    failures = []
    for key, node in sorted(input_nodes(after).items()):
        previous_node = before_nodes.get(key)
        if previous_node is not None and node.get("locked") == previous_node.get("locked"):
            continue
        if key not in direct:
            failures.append(f"{key}: only direct inputs may change; this node is indirect")
            continue
        if previous_node is None or node.get("original") != previous_node.get("original"):
            failures.append(f"{key}: the input was added or its source changed; review it manually")
            continue
        try:
            source = github_source(node["original"])
        except ValueError as error:
            failures.append(f"{key}: {error}")
            continue
        locked = node.get("locked", {})
        rev, modified = locked.get("rev"), locked.get("lastModified")
        if not isinstance(rev, str) or type(modified) is not int:
            failures.append(f"{key}: changed source has no rev or lastModified")
            continue
        if not became_tip_by(tips_for(source), rev, cutoff, modified - CLOCK_SKEW_SECONDS):
            failures.append(f"{key}: {rev} did not become the branch tip by {utc(cutoff)}")
    return failures

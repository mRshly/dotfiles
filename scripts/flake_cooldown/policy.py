from dataclasses import dataclass
from datetime import datetime, timezone

from .lockfile import direct_input_keys, github_source, input_nodes, parse, validate_github_locked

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


def became_tip_by(tips, rev, cutoff, not_before):
    for tip in tips:
        if tip.at < not_before:
            return False
        if tip.rev == rev and tip.at <= cutoff and tip.kind != BRANCH_DELETION:
            return True
    return False


def eligible_tip(tips, locked_rev, cutoff):
    newest = True
    for tip in tips:
        if tip.kind == BRANCH_DELETION and (newest or tip.at <= cutoff):
            raise ValueError(f"the branch was deleted at {utc(tip.at)}")
        newest = False
        if tip.at > cutoff:
            if tip.rev == locked_rev:
                return None
            continue
        return tip
    raise LookupError(f"branch history does not reach back to {utc(cutoff)}")


def eligible_updates(contents, tips_for, prefetch, now):
    lock = parse(contents)
    nodes = input_nodes(lock)
    updates = []
    for name, key in sorted(direct_input_keys(lock).items()):
        node = nodes[key]
        source = github_source(node["original"])
        tip = eligible_tip(tips_for(source), node["locked"].get("rev"), now - COOLDOWN_SECONDS)
        if tip is None or tip.rev == node["locked"].get("rev"):
            continue
        updates.append(Update(name, key, node["locked"], prefetch(source, tip.rev), tip))
    return updates


def _without_locked(node):
    return {field: value for field, value in node.items() if field != "locked"}


def cooldown_failures(previous, candidate, tips_for, now):
    before = parse(previous)
    after = parse(candidate)
    before_nodes = input_nodes(before)
    if before["nodes"][before["root"]] != after["nodes"][after["root"]] or set(before_nodes) != set(input_nodes(after)):
        return ["root: the inputs or the set of lock nodes changed; review them manually"]
    direct = set(direct_input_keys(after).values())
    cutoff = now - COOLDOWN_SECONDS
    failures = []
    for key, node in sorted(input_nodes(after).items()):
        previous_node = before_nodes.get(key)
        if previous_node is None or _without_locked(node) != _without_locked(previous_node):
            failures.append(f"{key}: the node was added or its source or inputs changed; review it manually")
            continue
        if node.get("locked") == previous_node.get("locked"):
            continue
        if key not in direct:
            failures.append(f"{key}: only direct inputs may change; this node is indirect")
            continue
        try:
            source = github_source(node["original"])
            locked = validate_github_locked(node.get("locked", {}), source, node.get("locked", {}).get("rev"))
        except ValueError as error:
            failures.append(f"{key}: {error}")
            continue
        not_before = locked["lastModified"] - CLOCK_SKEW_SECONDS
        if not became_tip_by(tips_for(source), locked["rev"], cutoff, not_before):
            failures.append(f"{key}: {locked['rev']} did not become the branch tip by {utc(cutoff)}")
    return failures

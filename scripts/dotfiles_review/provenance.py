CONTAINS_BASE = frozenset({"ahead", "identical"})


def _author(commit):
    return (commit["author"] or {}).get("login")


def _commit_facts(repository, before, commits, has_committed):
    logins = sorted({login for commit in commits if (login := _author(commit))})
    return {
        "unverified": [
            {"sha": commit["sha"], "reason": commit["commit"]["verification"]["reason"]}
            for commit in commits if not commit["commit"]["verification"]["verified"]
        ],
        "without_github_account": [commit["sha"] for commit in commits if _author(commit) is None],
        "first_time_authors": [login for login in logins if not has_committed(repository, login, before)],
    }


def inspect(repository, before, after, branch, compare, has_committed):
    update = compare(repository, before, after)
    facts = {
        "history_rewritten": update["status"] not in CONTAINS_BASE,
        "on_tracked_branch": compare(repository, after, branch)["status"] in CONTAINS_BASE,
        "commits": update["total_commits"],
    }
    if len(update["commits"]) < update["total_commits"]:
        return facts | {"incomplete": "too many commits to check signatures and authors"}
    return facts | _commit_facts(repository, before, update["commits"], has_committed)

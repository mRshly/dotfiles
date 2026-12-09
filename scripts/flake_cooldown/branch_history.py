import json
import os
import re
import urllib.parse
import urllib.request
from datetime import datetime

from .policy import BranchTip

API = "https://api.github.com"
TIP_KINDS = frozenset({
    "push", "force_push", "branch_creation", "branch_deletion", "pr_merge", "merge_queue_merge",
})
NEXT_LINK = re.compile(r'<([^>]+)>;\s*rel="next"')


def _get(url):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "flake-cooldown",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as response:
        link = NEXT_LINK.search(response.headers.get("Link", ""))
        return json.load(response), link.group(1) if link else None


def _repository(source):
    return f"{API}/repos/{urllib.parse.quote(source.owner)}/{urllib.parse.quote(source.repo)}"


def branch_of(source):
    if source.ref is not None:
        return source.ref
    repository, _ = _get(_repository(source))
    return repository["default_branch"]


def branch_tips(source):
    query = urllib.parse.urlencode({"ref": f"refs/heads/{branch_of(source)}", "per_page": 100})
    url = f"{_repository(source)}/activity?{query}"
    while url:
        activities, url = _get(url)
        for activity in activities:
            if activity["activity_type"] in TIP_KINDS:
                at = datetime.fromisoformat(activity["timestamp"].replace("Z", "+00:00"))
                yield BranchTip(activity["after"], int(at.timestamp()), activity["activity_type"])

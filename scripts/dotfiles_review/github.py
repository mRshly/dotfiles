import json
import os
import urllib.error
import urllib.request

API = "https://api.github.com"
RAW = "https://raw.githubusercontent.com"
DIFF_REFUSED = frozenset({404, 406, 422})
COMMIT_LIMIT = 250
PAGE = 100


class DiffUnavailable(Exception):
    pass


def _fetch(url, accept="application/vnd.github+json"):
    headers = {"Accept": accept, "User-Agent": "dotfiles-review"}
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token and url.startswith(f"{API}/"):
        headers["Authorization"] = f"Bearer {token}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as response:
            return response.read().decode(errors="replace")
    except urllib.error.HTTPError as error:
        if error.headers.get("X-RateLimit-Remaining") == "0":
            raise SystemExit("GitHub API rate limit reached. Set GH_TOKEN, or retry after the limit resets.") from error
        raise


def _api(path):
    return json.loads(_fetch(f"{API}/repos/{path}"))


def pull_request(repository, number):
    return _api(f"{repository}/pulls/{number}")


def compare(repository, base, head):
    path = f"{repository}/compare/{base}...{head}?per_page={PAGE}"
    result = _api(path)
    if result["total_commits"] <= COMMIT_LIMIT:
        for page in range(2, -(-result["total_commits"] // PAGE) + 1):
            result["commits"] += _api(f"{path}&page={page}")["commits"]
    return result


def diff(repository, base, head):
    try:
        return _fetch(f"{API}/repos/{repository}/compare/{base}...{head}", "application/vnd.github.diff")
    except urllib.error.HTTPError as error:
        if error.code in DIFF_REFUSED:
            raise DiffUnavailable(f"GitHub refused the diff with HTTP {error.code}") from error
        raise


def has_committed(repository, author, until):
    return bool(_api(f"{repository}/commits?sha={until}&author={author}&per_page=1"))


def releases(repository):
    return _api(f"{repository}/releases?per_page={PAGE}")


def file(repository, revision, path):
    return _fetch(f"{RAW}/{repository}/{revision}/{path}", "*/*")

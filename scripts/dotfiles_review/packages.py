import difflib
import json
import re
import subprocess


def nix_string(text):
    return json.dumps(text, ensure_ascii=False).replace("$", "\\$")


def evaluate(flake, lock):
    output = subprocess.run(
        ["nix", "eval", "--json", "--no-allow-import-from-derivation", "--no-write-lock-file",
         f"{flake}#lib.reviewPackages", "--apply", f"review: review {nix_string(lock)}"],
        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout
    return {package["name"]: package for package in json.loads(output)}


def changed(old, new):
    return sorted(name for name in old.keys() & new.keys() if old[name]["version"] != new[name]["version"])


def unmatched(old, new):
    return sorted(old.keys() ^ new.keys())


def definition_diff(before, after, before_name, after_name):
    return "".join(difflib.unified_diff(
        before.splitlines(keepends=True), after.splitlines(keepends=True), before_name, after_name))


def _index_of(releases, version):
    tag = re.compile(rf"(?:^|[^0-9.]){re.escape(version)}$")
    return next((index for index, release in enumerate(releases) if tag.search(release["tag_name"])), None)


def releases_between(releases, before, after):
    newest, oldest = _index_of(releases, after), _index_of(releases, before)
    if newest is None:
        return [], f"no GitHub release found for {after}"
    if oldest is None or oldest <= newest:
        return releases[newest:newest + 1], f"no GitHub release found for {before}, so only {after} is included"
    return releases[newest:oldest], None

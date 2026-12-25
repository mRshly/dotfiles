import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import github, hidden, lockfile, packages, provenance

REPOSITORY = "mRshly/dotfiles"


def release_notes(old, new, out):
    if new["upstream"] is None:
        return {"release_notes_incomplete": "the package has no GitHub source"}
    releases, incomplete = packages.releases_between(
        github.releases(new["upstream"]), old["version"], new["version"])
    result = {"release_notes_incomplete": incomplete} if incomplete else {}
    if releases:
        path = out / f"{new['name']}.release-notes.md"
        path.write_text("\n\n".join(f"# {release['tag_name']}\n\n{release['body'] or ''}" for release in releases))
        result["release_notes"] = path.name
    return result


def package_change(before, after, old, new, out):
    definitions = [github.file(lockfile.repository(node), node["locked"]["rev"], package["file"])
                   for node, package in ((before, old), (after, new))]
    (out / f"{new['name']}.diff").write_text(
        packages.definition_diff(*definitions, f"a/{old['file']}", f"b/{new['file']}"))
    return {"name": new["name"], "before": old["version"], "after": new["version"],
            "file": new["file"], "upstream": new["upstream"], **release_notes(old, new, out)}


def nixpkgs_change(flake, locks, before, after, out):
    out.mkdir()
    with ThreadPoolExecutor(max_workers=4) as pool:
        old, new = pool.map(lambda lock: packages.evaluate(flake, lock), locks)
        changes = list(pool.map(
            lambda name: package_change(before, after, old[name], new[name], out), packages.changed(old, new)))
    return {
        "packages": changes,
        "unmatched_packages": packages.unmatched(old, new),
        "incomplete": "only the definition file of each package in nix/home/packages.nix was compared; "
                      "the rest of nixpkgs and packages enabled through modules were not",
    }


def upstream_diff(repository, before, after, out):
    try:
        out.write_text(github.diff(repository, before, after))
    except github.DiffUnavailable as error:
        return {"incomplete": str(error)}
    return {"diff": out.name}


def input_change(flake, locks, name, old, new, out):
    change = {"input": name, "before": old, "after": new}
    if old is None or new is None or not lockfile.same_source(old, new):
        return change | {"incomplete": "the input was added, removed, or moved to another source"}
    repository = lockfile.repository(new)
    before, after = old["locked"]["rev"], new["locked"]["rev"]
    if before == after:
        return change
    change["provenance"] = provenance.inspect(
        repository, before, after, lockfile.tracked_branch(new), github.compare, github.has_committed)
    if name == "nixpkgs":
        return change | nixpkgs_change(flake, locks, old, new, out / name)
    return change | upstream_diff(repository, before, after, out / f"{name}.diff")


def input_changes(flake, locks, out):
    before, after = map(lockfile.direct_inputs, locks)
    return [input_change(flake, locks, name, before.get(name), after.get(name), out)
            for name in sorted(before.keys() | after.keys()) if before.get(name) != after.get(name)]


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def main():
    flake, number, out = sys.argv[1], int(sys.argv[2]), Path(sys.argv[3])
    out.mkdir(parents=True)
    pull = github.pull_request(REPOSITORY, number)
    head = pull["head"]["sha"]
    base = github.compare(REPOSITORY, pull["base"]["sha"], head)["merge_base_commit"]["sha"]
    (out / "pull-request.diff").write_text(github.diff(REPOSITORY, base, head))
    locks = [github.file(REPOSITORY, revision, "flake.lock") for revision in (base, head)]
    summary = {
        "number": number, "title": pull["title"], "author": pull["user"]["login"],
        "base": base, "head": head, "inputs": input_changes(flake, locks, out),
    }
    write_json(out / "summary.json", summary)
    write_json(out / "hidden-characters.json", hidden.report(out))


if __name__ == "__main__":
    main()

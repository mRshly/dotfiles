import json
import subprocess

from .lockfile import validate_github_locked


def prefetch(source, rev):
    output = subprocess.run(
        ["nix", "flake", "prefetch", "--json", f"github:{source.owner}/{source.repo}/{rev}"],
        check=True, stdout=subprocess.PIPE,
    ).stdout
    result = json.loads(output)
    return validate_github_locked({**result["locked"], "narHash": result["hash"]}, source, rev)


def verify_lock(checkout, candidate):
    subprocess.run(
        ["nix", "flake", "metadata", "--no-update-lock-file",
         "--reference-lock-file", str(candidate), str(checkout)],
        check=True, stdout=subprocess.DEVNULL,
    )

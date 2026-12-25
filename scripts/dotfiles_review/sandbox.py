import json
import os
import subprocess
import sys
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path

EXECUTABLE = "sbx"
MODEL_HOST = "api.anthropic.com:443"
UNRELATED_HOST = "example.com:443"
DENIED = 1
GITHUB_TOKENS = frozenset({"GH_TOKEN", "GITHUB_TOKEN"})
LIMITS = ("--cpus", "2", "--memory", "4g", "--skills", "off", "--static-mcp", "none")


class SandboxError(Exception):
    pass


def _environment():
    return {name: value for name, value in os.environ.items() if name not in GITHUB_TOKENS}


def _timed_out(command, timeout):
    return SandboxError(f"sbx {command} did not finish within {timeout} seconds")


def _failed(command, status):
    return SandboxError(f"sbx {command} failed with exit status {status}")


def sbx(*arguments, timeout=60, statuses=(0,)):
    try:
        result = subprocess.run([EXECUTABLE, *arguments], env=_environment(), stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    except FileNotFoundError as error:
        raise SandboxError("sbx is not installed") from error
    except subprocess.TimeoutExpired as error:
        raise _timed_out(arguments[0], timeout) from error
    if result.returncode not in statuses:
        raise _failed(arguments[0], result.returncode)
    return result.stdout.decode(errors="replace")


def stream(*arguments, timeout):
    expired = threading.Event()
    with subprocess.Popen([EXECUTABLE, *arguments], env=_environment(), stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          encoding="utf-8", errors="replace") as process:
        def expire():
            expired.set()
            process.kill()

        timer = threading.Timer(timeout, expire)
        timer.start()
        try:
            yield from process.stdout
            status = process.wait()
        finally:
            timer.cancel()
            process.kill()
    if expired.is_set():
        raise _timed_out(arguments[0], timeout)
    if status != 0:
        raise _failed(arguments[0], status)


def require_no_ssh_agent(run=sbx):
    if json.loads(run("settings", "get", "--json", "ssh.agentForwardingEnabled")).get("value") is not False:
        raise SandboxError("sandboxes can use the host SSH agent; "
                           "run: sbx settings set ssh.agentForwardingEnabled false")


def allowed_hosts(policy):
    return {
        resource for rule in policy["rules"]
        if rule["decision"] == "allow" and not rule["resource_type"].startswith("filesystem:")
        for resource in rule["resources"]
    }


def _can_reach(run, name, host):
    return json.loads(run("policy", "check", "network", "--json", "--sandbox", name, host,
                          statuses=(0, DENIED)))["allowed"]


def restrict_network(name, run=sbx):
    others = allowed_hosts(json.loads(run("policy", "ls", name, "--json"))) - {MODEL_HOST}
    if others:
        run("policy", "deny", "network", "--sandbox", name, ",".join(sorted(others)))
    reachable = {host for host in others | {UNRELATED_HOST} if _can_reach(run, name, host)}
    if reachable or not _can_reach(run, name, MODEL_HOST):
        raise SandboxError("the sandbox network could not be limited to the model API")


def _remove(name, run):
    try:
        run("rm", "--force", name)
    except SandboxError:
        print(f"Could not remove the sandbox. If it still exists, run: sbx rm --force {name}", file=sys.stderr)


@contextmanager
def disposable(name, read_only, run=sbx):
    with tempfile.TemporaryDirectory(prefix="dotfiles-review-") as directory:
        workspace = str(Path(directory).resolve())
        try:
            run("create", "--no-input", "--no-progress", "--name", name, *LIMITS,
                "claude", workspace, *(f"{path}:ro" for path in read_only), timeout=300)
            restrict_network(name, run)
            yield
        finally:
            _remove(name, run)

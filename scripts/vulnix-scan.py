import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path


TITLE = "vulnix"


def parse_report(output):
    try:
        entries = json.loads(output)
    except json.JSONDecodeError as error:
        raise ValueError(f"vulnix did not print a JSON report: {error}") from error
    if not isinstance(entries, list):
        raise ValueError("vulnix report is not a JSON list")
    findings = {}
    for item in entries:
        if not isinstance(item, dict) or not isinstance(item.get("pname"), str) \
                or not isinstance(item.get("affected_by"), list):
            raise ValueError(f"unexpected vulnix report entry: {item!r}")
        if item["affected_by"]:
            findings.setdefault(item["pname"], set()).update(item["affected_by"])
    return {name: sorted(cves) for name, cves in findings.items()}


def new_findings(previous, current):
    fresh = {}
    for name, cves in current.items():
        unseen = sorted(set(cves) - set(previous.get(name, [])))
        if unseen:
            fresh[name] = unseen
    return fresh


def load_findings(path):
    if not path.exists():
        return {}
    return json.loads(path.read_text())


def save_findings(path, findings):
    write_atomically(path, json.dumps(findings, indent=1, sort_keys=True) + "\n")


def write_atomically(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as temp:
        temp.write(text)
    Path(temp.name).replace(path)


def summary(findings):
    count = sum(len(cves) for cves in findings.values())
    return f"{count} new advisories: {', '.join(sorted(findings))}"


def notify(message):
    subprocess.run(["osascript",
                    "-e", "on run argv",
                    "-e", "display notification (item 1 of argv) with title (item 2 of argv)",
                    "-e", "end run",
                    message, TITLE], check=False)


def run_vulnix(system, whitelist):
    # vulnix は脆弱性の検出時もエラー時も終了コード 2 を返すため,
    # 成否は終了コードではなく JSON を読めたかどうかで判定する。
    result = subprocess.run(["vulnix", "--json", "--closure", "--whitelist", str(whitelist),
                             str(system)], capture_output=True, text=True)
    try:
        return result.stdout, parse_report(result.stdout)
    except ValueError as error:
        raise RuntimeError(f"vulnix exited with {result.returncode}: {error}\n"
                           f"{result.stderr[-2000:]}") from error


def scan(system, whitelist, state_dir):
    report, current = run_vulnix(system, whitelist)
    findings_path = state_dir / "findings.json"
    fresh = new_findings(load_findings(findings_path), current)
    write_atomically(state_dir / "report.json", report)
    save_findings(findings_path, current)
    if fresh:
        print(summary(fresh))
        for name, cves in sorted(fresh.items()):
            print(f"  {name}: {' '.join(cves)}")
        notify(summary(fresh))
    else:
        total = sum(len(cves) for cves in current.values())
        print(f"No new advisories ({total} known).")


def main():
    parser = argparse.ArgumentParser(description="Scan the running system with vulnix and "
                                                 "notify about advisories not seen before")
    parser.add_argument("--system", type=Path, default=Path("/run/current-system"))
    parser.add_argument("--whitelist", type=Path, required=True)
    parser.add_argument("--state-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        scan(args.system.resolve(strict=True), args.whitelist, args.state_dir)
    except (OSError, RuntimeError, ValueError) as error:
        print(f"vulnix scan failed: {error}", file=sys.stderr)
        notify("Scan failed. See ~/Library/Logs/vulnix-scan.log")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

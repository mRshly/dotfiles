import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path


TITLE = "vulnix"
TRACEBACK = "Traceback (most recent call last)"


def read_report(output):
    try:
        entries = json.loads(output)
    except json.JSONDecodeError as error:
        raise ValueError(f"vulnix did not print a JSON report: {error}") from error
    if not isinstance(entries, list):
        raise ValueError("vulnix report is not a JSON list")
    for item in entries:
        if not isinstance(item, dict) or not isinstance(item.get("pname"), str) \
                or not isinstance(item.get("affected_by"), list) \
                or not isinstance(item.get("whitelisted"), list):
            raise ValueError(f"unexpected vulnix report entry: {item!r}")
    return entries


def findings_of(entries):
    findings = {}
    for item in entries:
        if item["affected_by"]:
            findings.setdefault(item["pname"], set()).update(item["affected_by"])
    return {name: sorted(cves) for name, cves in findings.items()}


def exit_code_for(entries):
    """The status vulnix 1.12.5 returns with --show-whitelisted when the scan completes."""
    if any(item["affected_by"] for item in entries):
        return 2
    if any(item["whitelisted"] for item in entries):
        return 1
    return 0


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
    result = subprocess.run(["osascript",
                             "-e", "on run argv",
                             "-e", "display notification (item 1 of argv) with title (item 2 of argv)",
                             "-e", "end run",
                             message, TITLE], capture_output=True, text=True)
    return result.returncode == 0


def run_vulnix(system, whitelist):
    # vulnix は脆弱性の検出時もエラー時も終了コード 2 を返し, JSON を出した後に
    # NVD のキャッシュを閉じる段階で失敗することもある。そこで JSON を読めることに
    # 加え, 終了コードが JSON の中身から決まる値と一致し, トレースバックが無いことを求める。
    result = subprocess.run(["vulnix", "--json", "--show-whitelisted", "--closure",
                             "--whitelist", str(whitelist), str(system)],
                            capture_output=True, text=True)
    try:
        entries = read_report(result.stdout)
    except ValueError as error:
        raise RuntimeError(f"vulnix exited with {result.returncode}: {error}\n"
                           f"{result.stderr[-2000:]}") from error
    expected = exit_code_for(entries)
    if result.returncode != expected or TRACEBACK in result.stderr:
        raise RuntimeError(f"vulnix exited with {result.returncode}, but its report implies {expected}\n"
                           f"{result.stderr[-2000:]}")
    return result.stdout, findings_of(entries)


def scan(system, whitelist, state_dir):
    report, current = run_vulnix(system, whitelist)
    findings_path = state_dir / "findings.json"
    fresh = new_findings(load_findings(findings_path), current)
    write_atomically(state_dir / "report.json", report)
    if fresh:
        print(summary(fresh))
        for name, cves in sorted(fresh.items()):
            print(f"  {name}: {' '.join(cves)}")
        if not notify(summary(fresh)):
            raise RuntimeError("could not send the notification; the new advisories stay "
                               "unrecorded so that the next scan reports them again")
    save_findings(findings_path, current)
    if not fresh:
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
        if not notify("Scan failed. See ~/Library/Logs/vulnix-scan.log"):
            print("could not send the failure notification either", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

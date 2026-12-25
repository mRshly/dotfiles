import json
import secrets
import subprocess
from pathlib import Path

from . import hidden, material, sandbox, verdict
from .progress import Progress

PACKAGE = Path(__file__).resolve().parent
TOOLS = ("Read", "Grep", "Glob")
REVIEW_TIMEOUT = 600


def checkout(revision):
    output = subprocess.run(
        ["nix", "flake", "prefetch", "--json", f"github:{material.REPOSITORY}/{revision}"],
        check=True, stdout=subprocess.PIPE).stdout
    return json.loads(output)["storePath"]


def reviewer_command(repository):
    return [
        "claude", "-p", "--tools", ",".join(TOOLS), "--allowedTools", ",".join(TOOLS), "--permission-mode", "dontAsk",
        "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence", "--setting-sources", "",
        "--add-dir", repository, str(PACKAGE), "--output-format", "stream-json", "--verbose",
        "--json-schema", json.dumps(verdict.ANSWER_SCHEMA, ensure_ascii=False),
        "--", f"カレントディレクトリに集めた PR の材料を、{PACKAGE}/guide.md に従ってレビューしてください。"
              f"PR を適用する前のリポジトリは {repository} にあります。",
    ]


def _event(line):
    try:
        event = json.loads(line)
    except ValueError:
        return {}
    return event if isinstance(event, dict) else {}


def _reads(event):
    content = event["message"]["content"] if event.get("type") == "assistant" else []
    return sum(block["type"] == "tool_use" and block["name"] in TOOLS for block in content)


def read_answer(lines, on_reads):
    count, result = 0, None
    for event in map(_event, lines):
        if reads := _reads(event):
            count += reads
            on_reads(count)
        if event.get("type") == "result":
            result = event
    return verdict.parse_answer(result)


def ask_reviewer(number, directory, repository, progress):
    name = f"dotfiles-review-{number}-{secrets.token_hex(4)}"
    progress.stage(f"サンドボックス {name} を準備しています")
    with sandbox.disposable(name, [directory, repository, PACKAGE]):
        progress.stage("レビューしています")
        return read_answer(
            sandbox.stream("exec", "--workdir", str(directory), name, *reviewer_command(repository),
                           timeout=REVIEW_TIMEOUT),
            progress.reads)


def run(flake, number, out):
    sandbox.require_no_ssh_agent()
    out.mkdir(parents=True)
    progress = Progress()
    progress.stage(f"PR #{number} の材料を集めています")
    summary, hidden_characters = material.collect(flake, number, out / "material")
    result = {"number": number, "head": summary["head"], "verdict": verdict.NO_VERDICT,
              "script_warnings": verdict.warnings(summary, hidden_characters), "reviewer_verdict": None}
    try:
        reviewer_verdict, report = ask_reviewer(number, out / "material", checkout(summary["base"]), progress)
    except (sandbox.SandboxError, verdict.InvalidAnswer) as error:
        result["error"] = str(error)
    else:
        result |= {"reviewer_verdict": reviewer_verdict,
                   "verdict": verdict.combine(result["script_warnings"], reviewer_verdict)}
        (out / "report.md").write_text(hidden.reveal(report) + "\n")
    material.write_json(out / "result.json", result)
    reviewed = result["verdict"] != verdict.NO_VERDICT
    progress.finish("done" if reviewed else "error", f"PR #{number} の判定: {result['verdict']}")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if reviewed else 1

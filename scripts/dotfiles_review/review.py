import json
import secrets
import subprocess
from pathlib import Path

from . import hidden, material, sandbox, verdict

PACKAGE = Path(__file__).resolve().parent
TOOLS = "Read,Grep,Glob"
REVIEW_TIMEOUT = 600


def checkout(revision):
    output = subprocess.run(
        ["nix", "flake", "prefetch", "--json", f"github:{material.REPOSITORY}/{revision}"],
        check=True, stdout=subprocess.PIPE).stdout
    return json.loads(output)["storePath"]


def reviewer_command(repository):
    return [
        "claude", "-p", "--tools", TOOLS, "--allowedTools", TOOLS, "--permission-mode", "dontAsk",
        "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence", "--setting-sources", "",
        "--add-dir", repository, str(PACKAGE), "--output-format", "json",
        "--json-schema", json.dumps(verdict.ANSWER_SCHEMA, ensure_ascii=False),
        "--", f"カレントディレクトリに集めた PR の材料を、{PACKAGE}/guide.md に従ってレビューしてください。"
              f"PR を適用する前のリポジトリは {repository} にあります。",
    ]


def ask_reviewer(number, directory, repository):
    name = f"dotfiles-review-{number}-{secrets.token_hex(4)}"
    with sandbox.disposable(name, [directory, repository, PACKAGE]):
        output = sandbox.sbx("exec", "--workdir", str(directory), name, *reviewer_command(repository),
                             timeout=REVIEW_TIMEOUT)
    return verdict.parse_answer(output)


def run(flake, number, out):
    sandbox.require_no_ssh_agent()
    out.mkdir(parents=True)
    summary, hidden_characters = material.collect(flake, number, out / "material")
    result = {"number": number, "head": summary["head"], "verdict": verdict.NO_VERDICT,
              "script_warnings": verdict.warnings(summary, hidden_characters), "reviewer_verdict": None}
    try:
        reviewer_verdict, report = ask_reviewer(number, out / "material", checkout(summary["base"]))
    except (sandbox.SandboxError, verdict.InvalidAnswer) as error:
        result["error"] = str(error)
    else:
        result |= {"reviewer_verdict": reviewer_verdict,
                   "verdict": verdict.combine(result["script_warnings"], reviewer_verdict)}
        (out / "report.md").write_text(hidden.reveal(report) + "\n")
    material.write_json(out / "result.json", result)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return int(result["verdict"] == verdict.NO_VERDICT)

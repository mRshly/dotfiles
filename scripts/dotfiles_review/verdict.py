import json
import re

SECURITY_RISK = "セキュリティリスクあり"
ACTION_REQUIRED = "要対応"
NEEDS_CHECK = "要確認"
LOW_RISK = "低リスク"
NO_VERDICT = "判定なし"
SEVERITY = (LOW_RISK, NEEDS_CHECK, ACTION_REQUIRED, SECURITY_RISK)
ANSWER_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["verdict", "report"],
    "properties": {"verdict": {"enum": list(SEVERITY)}, "report": {"type": "string"}},
}
PLAIN_NAME = re.compile(r"[A-Za-z0-9._-]{1,64}")


class InvalidAnswer(Exception):
    pass


def parse_answer(output):
    try:
        answer = json.loads(output)["structured_output"]
        verdict, report = answer["verdict"], answer["report"]
    except (ValueError, KeyError, TypeError) as error:
        raise InvalidAnswer("the reviewer did not return the required format") from error
    if verdict not in SEVERITY or not isinstance(report, str):
        raise InvalidAnswer("the reviewer did not return the required format")
    return verdict, report


def _input_warnings(change):
    provenance = change.get("provenance", {})
    if provenance.get("history_rewritten"):
        yield SECURITY_RISK, "前の版が新しい版の履歴にない"
    if provenance.get("on_tracked_branch") is False:
        yield SECURITY_RISK, "追跡中のブランチにないコミット"
    if any(commit["reason"] != "unsigned" for commit in provenance.get("unverified", [])):
        yield NEEDS_CHECK, "署名の検証に失敗したコミットがある"
    if "incomplete" in change and "packages" not in change:
        yield NEEDS_CHECK, "取得元が変わったか、差分を取得できない"


def warnings(summary, hidden_characters):
    found = [
        {"verdict": verdict, "input": change["input"] if PLAIN_NAME.fullmatch(change["input"]) else None,
         "reason": reason}
        for change in summary["inputs"] for verdict, reason in _input_warnings(change)
    ]
    if hidden_characters["suspicious"]:
        found.append({"verdict": NEEDS_CHECK, "input": None, "reason": "目に見えない文字がある"})
    return found


def combine(script_warnings, reviewer_verdict):
    if reviewer_verdict not in SEVERITY:
        return NO_VERDICT
    return max([reviewer_verdict, *(warning["verdict"] for warning in script_warnings)], key=SEVERITY.index)

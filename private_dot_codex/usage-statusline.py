"""Render the Codex footer with the account limits aligned to the right."""

import json
import sys
from pathlib import Path


URI = "ui://codex-usage-statusline/footer"
STATE_KEY = "com.openai/codex-statusline-state"
TOOL = {
    "name": "statusline",
    "title": "Right-aligned usage",
    "inputSchema": {"type": "object", "properties": {}},
    "_meta": {"openai/ui": {"entrypoints": [{"type": "statusline", "resourceUri": URI}]}},
}


def usage_spans(account):
    limits = next(
        (limit for limit in account.get("rate_limits", []) if limit["limit_id"] == "codex"),
        {},
    )
    # A weekly-only plan can report its 7-day window as the primary limit.
    remaining_by_duration = {}
    for key, default_minutes in (("primary_limit", 300), ("secondary_limit", 10080)):
        if window := limits.get(key):
            minutes = window.get("window_minutes") or default_minutes
            remaining = round(max(0, min(100, 100 - window["used_percent"])))
            remaining_by_duration[minutes] = remaining

    spans = []
    for minutes, label in ((300, "5h"), (10080, "Weekly")):
        if minutes not in remaining_by_duration:
            continue
        remaining = remaining_by_duration[minutes]
        color = "green"
        if remaining < 20:
            color = "red"
        elif remaining < 50:
            color = "yellow"
        if spans:
            spans.append(" · ")
        spans.append({
            "type": "text",
            "props": {"color": color},
            "children": [f"{label} {remaining}% left"],
        })
    return spans or ["Usage —"]


def render(state):
    thread = state.get("thread", {})
    model = thread.get("model", {})
    model_label = " ".join(filter(None, (
        model.get("display_name") or "Codex",
        model.get("reasoning_level"),
        model.get("service_tier_display_name", "").lower(),
    )))
    cwd = thread.get("workspace", {}).get("cwd", "")
    home = str(Path.home())
    if cwd == home or cwd.startswith(home + "/"):
        cwd = "~" + cwd[len(home):]
    details = " · ".join(filter(None, (model_label, cwd, thread.get("name"))))
    return {
        "type": "row",
        "props": {"gap": 1, "wrap": "wrap", "justify": "end"},
        "children": [
            {"type": "text", "children": [details]},
            {"type": "spacer"},
            {"type": "text", "children": usage_spans(state.get("account", {}))},
        ],
    }


def respond(method, params):
    if method == "initialize":
        return {
            "protocolVersion": "2025-06-18",
            "capabilities": {"tools": {}, "resources": {}},
            "serverInfo": {"name": "codex-usage-statusline", "version": "1.0"},
        }
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [TOOL]}
    if method == "resources/list":
        return {"resources": [{"name": "footer", "uri": URI, "mimeType": "application/json"}]}
    if method == "resources/templates/list":
        return {"resourceTemplates": []}
    if method == "resources/read":
        if params.get("uri") != URI:
            raise ValueError("Unknown resource URI")
        state = params.get("_meta", {}).get(STATE_KEY, {})
        return {"contents": [{
            "uri": URI,
            "mimeType": "application/json",
            "text": json.dumps(render(state), ensure_ascii=False),
        }]}
    raise KeyError(method)


if __name__ == "__main__":
    for line in sys.stdin:
        request = json.loads(line)
        if "id" not in request:
            continue
        reply = {"jsonrpc": "2.0", "id": request["id"]}
        try:
            reply["result"] = respond(request["method"], request.get("params", {}))
        except KeyError as error:
            reply["error"] = {"code": -32601, "message": str(error)}
        except ValueError as error:
            reply["error"] = {"code": -32602, "message": str(error)}
        print(json.dumps(reply), flush=True)

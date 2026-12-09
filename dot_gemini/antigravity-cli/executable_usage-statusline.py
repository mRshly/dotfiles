#!/usr/bin/env python3
"""Render Antigravity CLI quota usage right-aligned and update RunCat Neo."""

from __future__ import annotations

import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

SCRIPT_DIR = str(Path(__file__).resolve().parent)
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import runcat_usage

RESET = "\033[0m"
DIM = "\033[90m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
RED = "\033[31m"
SEPARATOR = f"{DIM} | {RESET}"
UNAVAILABLE = f"{DIM}Usage —{RESET}"

ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*m")
RIGHT_MARGIN = 2


def visible_width(text: str) -> int:
    plain = ANSI_ESCAPE_RE.sub("", text)
    return sum(
        2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
        for ch in plain
    )


def align_right(
    text: str,
    terminal_width: Any,
    margin: int = RIGHT_MARGIN,
) -> str:
    if not runcat_usage.is_number(terminal_width):
        return text
    padding = int(terminal_width) - margin - visible_width(text)
    if padding <= 0:
        return text
    return (" " * padding) + text


def remaining_color(percent: int) -> str:
    if percent < 20:
        return RED
    if percent < 50:
        return YELLOW
    return GREEN


def format_bucket(
    bucket_id: str,
    bucket: dict[str, Any],
    now: datetime,
) -> Optional[str]:
    fraction = bucket.get("remaining_fraction")
    amount = bucket.get("remaining_amount")
    if runcat_usage.is_number(fraction):
        clamped = max(0.0, min(1.0, float(fraction)))
        percent = round(clamped * 100)
        value_text = f"{percent}% left"
        color = remaining_color(percent)
    elif runcat_usage.is_number(amount):
        numeric_amount = float(amount)
        display_amount = (
            str(int(numeric_amount))
            if numeric_amount.is_integer()
            else f"{numeric_amount:.1f}"
        )
        value_text = f"{display_amount} left"
        color = RED if numeric_amount <= 0 else GREEN
    else:
        return None

    reset_seconds = runcat_usage.remaining_reset_seconds(bucket, now)
    duration = (
        runcat_usage.format_duration(reset_seconds)
        if reset_seconds is not None
        else None
    )
    reset_suffix = f" ({duration})" if duration else ""
    label = runcat_usage.bucket_label(bucket_id)
    return f"{color}{label} {value_text}{reset_suffix}{RESET}"


def render(payload: Any, now: Optional[datetime] = None) -> str:
    if not isinstance(payload, dict):
        return UNAVAILABLE
    current_time = now or datetime.now(timezone.utc)
    segments = []
    for bucket_id, bucket in runcat_usage.select_buckets(
        payload.get("quota"),
        payload.get("model"),
    ):
        formatted = format_bucket(bucket_id, bucket, current_time)
        if formatted is not None:
            segments.append(formatted)
    content = SEPARATOR.join(segments) if segments else UNAVAILABLE
    return align_right(content, payload.get("terminal_width"))


def main() -> None:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except (ValueError, TypeError):
        payload = {}
    try:
        runcat_usage.update_snapshot(payload)
    except Exception:
        pass
    print(render(payload))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Write Antigravity CLI usage snapshots for RunCat Neo Custom Metrics."""

from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

DEFAULT_OUT_FILE = Path.home() / ".gemini" / "antigravity-cli" / "runcat-usage.json"
TITLE = "Antigravity"
SYMBOL = "staroflife"

THIRD_PARTY_MODEL_MARKERS = ("claude", "gpt")
GEMINI_MODEL_MARKERS = ("gemini", "orchestrator")


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def output_path() -> Path:
    configured = os.environ.get("RUNCAT_OUT_FILE")
    return Path(configured) if configured else DEFAULT_OUT_FILE


def preferred_group_prefix(model: Any) -> str:
    if not isinstance(model, dict):
        return "gemini-"
    identity = " ".join(
        str(model.get(key) or "") for key in ("id", "display_name")
    ).lower()
    if any(marker in identity for marker in GEMINI_MODEL_MARKERS):
        return "gemini-"
    if any(marker in identity for marker in THIRD_PARTY_MODEL_MARKERS):
        return "3p-"
    return "gemini-"


def bucket_sort_key(bucket_id: str) -> tuple[int, str]:
    if bucket_id == "5h" or bucket_id.endswith("-5h"):
        return (0, bucket_id)
    if bucket_id == "weekly" or bucket_id.endswith("-weekly"):
        return (1, bucket_id)
    return (2, bucket_id)


def bucket_label(bucket_id: str) -> str:
    if bucket_id == "5h" or bucket_id.endswith("-5h"):
        return "5h"
    if bucket_id == "weekly" or bucket_id.endswith("-weekly"):
        return "7d"
    return bucket_id


def select_buckets(quota: Any, model: Any) -> list[tuple[str, dict[str, Any]]]:
    if not isinstance(quota, dict):
        return []
    enabled = [
        (bucket_id, bucket)
        for bucket_id, bucket in quota.items()
        if isinstance(bucket, dict) and not bucket.get("disabled")
    ]
    prefix = preferred_group_prefix(model)
    matching = [item for item in enabled if item[0].startswith(prefix)]
    selected = matching or enabled
    return sorted(selected, key=lambda item: bucket_sort_key(item[0]))


def parse_iso_timestamp(value: Any) -> Optional[datetime]:
    if not isinstance(value, str) or not value.strip():
        return None
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed


def remaining_reset_seconds(bucket: dict[str, Any], now: datetime) -> Optional[int]:
    raw_seconds = bucket.get("reset_in_seconds")
    if is_number(raw_seconds) and raw_seconds > 0:
        return int(raw_seconds)
    reset_at = parse_iso_timestamp(bucket.get("reset_time"))
    if reset_at is None:
        return None
    delta = int((reset_at - now).total_seconds())
    return delta if delta > 0 else None


def format_duration(seconds: int) -> Optional[str]:
    if seconds <= 0:
        return None
    if seconds < 60:
        return "<1m"
    total_minutes = seconds // 60
    days, rem_minutes = divmod(total_minutes, 24 * 60)
    hours, minutes = divmod(rem_minutes, 60)
    if days > 0:
        return f"{days}d{hours}h" if hours > 0 else f"{days}d"
    if hours > 0:
        return f"{hours}h{minutes}m" if minutes > 0 else f"{hours}h"
    return f"{minutes}m"


def percent_metric(
    title: str,
    used_percent: Any,
    suffix: str = "",
) -> Optional[dict[str, Any]]:
    if not is_number(used_percent):
        return None
    clamped = min(max(float(used_percent), 0.0), 100.0)
    displayed = round(clamped, 1)
    return {
        "title": title,
        "formattedValue": f"{displayed:g}%{suffix}",
        "normalizedValue": round(clamped / 100.0, 4),
    }


def model_display_name(model: Any) -> Optional[str]:
    if not isinstance(model, dict):
        return None
    name = model.get("display_name") or model.get("id")
    return str(name) if isinstance(name, str) and name.strip() else None


def quota_metric(
    bucket_id: str,
    bucket: dict[str, Any],
    now: datetime,
) -> Optional[dict[str, Any]]:
    fraction = bucket.get("remaining_fraction")
    if not is_number(fraction):
        return None
    clamped_remaining = min(max(float(fraction), 0.0), 1.0)
    used_percent = (1.0 - clamped_remaining) * 100.0
    reset_seconds = remaining_reset_seconds(bucket, now)
    duration = format_duration(reset_seconds) if reset_seconds is not None else None
    suffix = f" ({duration})" if duration else ""
    return percent_metric(bucket_label(bucket_id), used_percent, suffix=suffix)


def build_snapshot(
    payload: Any,
    now: Optional[datetime] = None,
) -> Optional[dict[str, Any]]:
    if not isinstance(payload, dict):
        return None
    current_time = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    model_name = model_display_name(payload.get("model"))
    context_window = payload.get("context_window")
    context_pct = (
        context_window.get("used_percentage")
        if isinstance(context_window, dict)
        else None
    )
    context_metric = percent_metric("Context", context_pct)
    quota_metrics = []
    for bucket_id, bucket in select_buckets(payload.get("quota"), payload.get("model")):
        metric = quota_metric(bucket_id, bucket, current_time)
        if metric is not None:
            quota_metrics.append(metric)

    if model_name is None and context_metric is None and not quota_metrics:
        return None

    metrics: list[dict[str, Any]] = [
        {"title": "Model", "formattedValue": model_name or TITLE}
    ]
    if context_metric is not None:
        metrics.append(context_metric)
    metrics.extend(quota_metrics)

    snapshot: dict[str, Any] = {
        "title": TITLE,
        "symbol": SYMBOL,
        "metrics": metrics,
        "lastUpdatedDate": current_time.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    if context_metric is not None:
        snapshot["metricsBarValue"] = context_metric["formattedValue"]
    return snapshot


def write_snapshot(snapshot: dict[str, Any], destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".runcat-", dir=str(destination.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(snapshot, stream, ensure_ascii=False)
        os.replace(temporary, destination)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def update_snapshot(
    payload: Any,
    destination: Optional[Path] = None,
    now: Optional[datetime] = None,
) -> Optional[dict[str, Any]]:
    snapshot = build_snapshot(payload, now=now)
    if snapshot is not None:
        write_snapshot(snapshot, destination or output_path())
    return snapshot


def main() -> int:
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
        update_snapshot(payload)
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Show the weekly plan limit percent. Dollar balances are omitted."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import cast

TAIL_BYTES: int = 512_000


def grok_root() -> Path:
    """Return $GROK_HOME when set, otherwise ~/.grok."""
    raw = os.environ.get("GROK_HOME", "").strip()
    if raw:
        return Path(raw).expanduser()
    return Path.home() / ".grok"


def billing_log_path() -> Path:
    """Return the billing log for the active Grok home."""
    return grok_root() / "logs" / "unified.jsonl"


def cache_file_path() -> Path:
    """Return the usage cache, isolated when GROK_HOME is not ~/.grok."""
    root = grok_root().expanduser()
    default_root = (Path.home() / ".grok").expanduser()
    base = Path.home() / ".cache" / "grok"
    try:
        resolved = root.resolve()
        same_install = resolved == default_root.resolve()
    except OSError:
        resolved = root
        same_install = root == default_root
    if same_install:
        return base / "statusline-usage.json"
    digest = hashlib.sha256(os.fsencode(resolved)).hexdigest()[:16]
    return base / digest / "statusline-usage.json"


def percent_text(value: object) -> str | None:
    """Format a numeric percentage without trailing .0, rejecting booleans."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if number.is_integer():
        return str(int(number))
    return f"{number:g}"


def context_line(payload: Mapping[str, object]) -> str | None:
    """Format the context window percentage line from stdin payload."""
    window = payload.get("context_window")
    if not isinstance(window, dict):
        return None
    window_map = cast(dict[object, object], window)
    percent = window_map.get("used_percentage")
    if isinstance(percent, int) and not isinstance(percent, bool):
        return f"ctx {percent}%"
    return None


def weekly_percent(value: object) -> int | float | None:
    """Extract the weekly creditUsagePercent from nested Grok billing JSON."""
    found: int | float | None = None

    def walk(node: object) -> None:
        nonlocal found
        if isinstance(node, dict):
            node_map = cast(dict[object, object], node)
            period = node_map.get("currentPeriod")
            period_type = ""
            if isinstance(period, dict):
                period_map = cast(dict[object, object], period)
                period_type = str(period_map.get("type") or "")
            elif isinstance(period, str):
                period_type = period
            percent = node_map.get("creditUsagePercent")
            if (
                "WEEKLY" in period_type.upper()
                and isinstance(percent, (int, float))
                and not isinstance(percent, bool)
            ):
                found = percent
            for child in node_map.values():
                walk(child)
        elif isinstance(node, list):
            for child in cast(list[object], node):
                walk(child)

    walk(value)
    return found


def weekly_line(percent: object) -> str | None:
    """Format the weekly credit usage line."""
    text = percent_text(percent)
    if text is None:
        return None
    return f"weekly {text}%"


def from_billing_log() -> int | float | None:
    """Read the latest weekly creditUsagePercent from the Grok billing log tail."""
    log_path = billing_log_path()
    if not log_path.is_file():
        return None
    try:
        size = log_path.stat().st_size
        with log_path.open("rb") as handle:
            handle.seek(max(0, size - TAIL_BYTES))
            raw = handle.read().decode("utf-8", errors="ignore")
    except OSError:
        return None
    latest: int | float | None = None
    for line in raw.splitlines():
        if "billing: fetched credits config" not in line:
            continue
        try:
            event: object = json.loads(line)
        except json.JSONDecodeError:
            continue
        percent = weekly_percent(event)
        if percent is not None:
            latest = percent
    return latest


def _write_cache(percent: float) -> None:
    """Persist the weekly creditUsagePercent to the statusline cache file."""
    cache_path = cache_file_path()
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps({"creditUsagePercent": percent}) + "\n", encoding="utf-8")
    except OSError:
        pass


def refresh() -> None:
    """Refresh cached weekly credit usage via grok usage CLI or billing log."""
    percent: int | float | None = None
    try:
        completed: subprocess.CompletedProcess[str] | None = subprocess.run(
            ["grok", "usage", "--json"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        completed = None
    if completed is not None and completed.returncode == 0 and completed.stdout.strip():
        try:
            parsed: object = json.loads(completed.stdout)
        except json.JSONDecodeError:
            parsed = None
        if parsed is not None:
            percent = weekly_percent(parsed)
    if percent is None:
        percent = from_billing_log()
    if percent is None:
        return
    _write_cache(percent)


def cached_percent() -> int | float | None:
    """Load the cached weekly creditUsagePercent if available and valid."""
    cache_path = cache_file_path()
    if not cache_path.is_file():
        return None
    try:
        parsed: object = json.loads(cache_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(parsed, dict):
        return None
    parsed_map = cast(dict[object, object], parsed)
    percent = parsed_map.get("creditUsagePercent")
    if isinstance(percent, (int, float)) and not isinstance(percent, bool):
        return percent
    return None


def main() -> None:
    """Read Grok statusline JSON on stdin and emit up to 5 status lines."""
    raw = sys.stdin.read()
    try:
        payload: object = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    payload_map = cast(dict[str, object], payload)
    if payload_map.get("trigger") == "refresh_interval":
        refresh()
    percent = cached_percent()
    if percent is None:
        percent = from_billing_log()
        if percent is not None:
            _write_cache(percent)
    lines: list[str] = []
    weekly = weekly_line(percent)
    if weekly:
        lines.append(weekly)
    context = context_line(payload_map)
    if context:
        lines.append(context)
    if lines:
        sys.stdout.write("\n".join(lines[:5]) + "\n")


if __name__ == "__main__":
    main()

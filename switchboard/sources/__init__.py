"""Readers that turn each tool's local session files into `Session` records.

These formats are internal to Claude Code and Codex and can change with any update,
so every parser ignores unknown entry types and tolerates missing fields.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any


def iter_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    """Yield JSON objects from a JSONL file, skipping blank, partial or invalid lines."""
    with path.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue  # e.g. a half-written last line while the tool is still writing
            if isinstance(obj, dict):
                yield obj


def parse_iso(ts: Any) -> float | None:
    """ISO-8601 timestamp (with trailing Z) -> epoch seconds."""
    if not isinstance(ts, str) or not ts:
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def ms_to_s(value: Any) -> float | None:
    return value / 1000 if isinstance(value, (int, float)) and value > 0 else None


def looks_like_noise(text: str) -> bool:
    """Injected context rather than something a person typed or read
    (slash-command echoes, system reminders, environment blocks)."""
    stripped = text.lstrip()
    return stripped.startswith("<") or stripped.startswith("Caveat:")

"""The common session record that every source produces."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

ToolName = Literal["claude", "codex"]

# active = the tool process is running and working on a turn
# idle   = the tool process is running and waiting on the user
# closed = no live process for this session
SessionStatus = Literal["active", "idle", "closed"]

MAX_MESSAGE_CHARS = 600
MAX_TITLE_CHARS = 120


@dataclass
class Session:
    tool: ToolName
    session_id: str
    project_path: str
    title: str
    status: SessionStatus
    last_activity: float | None  # epoch seconds
    started_at: float | None  # epoch seconds
    last_message: str
    last_message_role: Literal["user", "assistant"] | None
    git_branch: str | None = None
    transcript_path: str | None = None
    pid: int | None = None
    forked_from: str | None = None  # session id this one was forked from
    activity: list[list[float]] = field(default_factory=list)  # [start, end] spans, epoch s
    tokens: dict[str, int] = field(default_factory=dict)  # input/output/cache_write/cache_read
    cost_usd: float | None = None  # API-equivalent estimate; None = no known price
    cost_partial: bool = False  # some tokens came from a model with no known price
    limits: dict[str, Any] | None = None  # Codex plan usage snapshot (see sources/codex.py)

    @property
    def project_name(self) -> str:
        return project_name(self.project_path)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["project_name"] = self.project_name
        return data


def usage_fields(usage: dict[str, Any] | None) -> dict[str, Any]:
    """Session fields from a `pricing.Usage.as_dict()` summary."""
    usage = usage or {}
    tokens = usage.get("tokens") or {}
    total = sum(tokens.values())
    unpriced = usage.get("unpriced") or 0
    priced = total > unpriced
    return {
        "tokens": tokens,
        "cost_usd": round(usage.get("cost") or 0.0, 6) if priced else None,
        "cost_partial": priced and unpriced > 0,
    }


def project_name(path: str) -> str:
    """Last folder name of a path, for either Windows or POSIX separators."""
    parts = [p for p in re.split(r"[\\/]+", path or "") if p]
    return parts[-1] if parts else (path or "(unknown)")


def clip(text: str | None, limit: int) -> str:
    """Collapse whitespace and cut text to `limit` characters."""
    if not text:
        return ""
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"

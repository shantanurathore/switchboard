"""Claude Code sessions.

Layout (Claude Code 2.1.x):
  <home>/projects/<encoded-cwd>/<sessionId>.jsonl   transcript, one JSON entry per line
  <home>/projects/<encoded-cwd>/<sessionId>/subagents/  subagent transcripts (not listed as
                                                      sessions; their tokens count toward it)
  <home>/sessions/<pid>.json                          exists while a session's process runs;
                                                      has sessionId, cwd, status ("busy", ...)
The folder name is a lossy encoding of the path, so the real path comes from `cwd` entries.
Assistant entries carry `message.usage` (tokens) and `message.model`. One API response is
written as several entries (one per content block) that repeat the same `message.id` and
usage, so usage is counted once per id.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from ..cache import ParseCache
from ..models import MAX_MESSAGE_CHARS, MAX_TITLE_CHARS, Session, clip, usage_fields
from ..platform import pid_alive
from ..pricing import PRICING_VERSION, Usage
from . import activity_spans, iter_jsonl, looks_like_noise, ms_to_s, parse_iso

log = logging.getLogger(__name__)

PARSER_KEY = f"claude-v3+{PRICING_VERSION}"


def _text_of(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            block.get("text", "")
            for block in content
            if isinstance(block, dict) and block.get("type") == "text" and block.get("text")
        )
    return ""


def _collect_usage(entry: dict[str, Any], usages: dict[str, tuple[Any, dict[str, Any]]]) -> None:
    message = entry.get("message")
    if entry.get("type") != "assistant" or not isinstance(message, dict):
        return
    usage = message.get("usage")
    if isinstance(usage, dict):
        key = message.get("id") or f"line-{len(usages)}"
        usages[key] = (message.get("model"), usage)  # repeats of one response: last wins


def _total(usages: dict[str, tuple[Any, dict[str, Any]]]) -> dict[str, Any]:
    total = Usage()
    for model, usage in usages.values():
        total.add_claude(model, usage)
    return total.as_dict()


def parse_usage(path: Path) -> dict[str, Any]:
    """Token and cost totals of a transcript (used for subagent transcripts)."""
    usages: dict[str, tuple[Any, dict[str, Any]]] = {}
    for entry in iter_jsonl(path):
        _collect_usage(entry, usages)
    return _total(usages)


def parse_transcript(path: Path) -> dict[str, Any]:
    """Summarize one transcript: title, path, timestamps and last readable message."""
    s: dict[str, Any] = {
        "session_id": path.stem,
        "cwd": None,
        "git_branch": None,
        "title": None,
        "first_prompt": None,
        "started_at": None,
        "last_activity": None,
        "last_message": "",
        "last_message_role": None,
        "activity": [],
    }
    times: list[float] = []
    usages: dict[str, tuple[Any, dict[str, Any]]] = {}
    for entry in iter_jsonl(path):
        _collect_usage(entry, usages)
        kind = entry.get("type")
        if kind == "ai-title" and entry.get("aiTitle"):
            s["title"] = entry["aiTitle"]
            continue
        if kind not in ("user", "assistant") or entry.get("isSidechain") or entry.get("isMeta"):
            continue
        ts = parse_iso(entry.get("timestamp"))
        if ts is not None:
            s["started_at"] = s["started_at"] or ts
            s["last_activity"] = ts
            times.append(ts)
        s["cwd"] = entry.get("cwd") or s["cwd"]
        s["git_branch"] = entry.get("gitBranch") or s["git_branch"]

        message = entry.get("message")
        text = _text_of(message.get("content") if isinstance(message, dict) else None).strip()
        if not text or (kind == "user" and looks_like_noise(text)):
            continue  # tool calls, tool results, command echoes
        if kind == "user" and s["first_prompt"] is None:
            s["first_prompt"] = clip(text, MAX_TITLE_CHARS)
        s["last_message"] = clip(text, MAX_MESSAGE_CHARS)
        s["last_message_role"] = kind
    s["activity"] = activity_spans(times)
    s["usage"] = _total(usages)
    return s


def read_live_sessions(home: Path) -> dict[str, dict[str, Any]]:
    """sessionId -> live info, for session processes that are still running."""
    live: dict[str, dict[str, Any]] = {}
    sessions_dir = home / "sessions"
    if not sessions_dir.is_dir():
        return live
    for f in sessions_dir.glob("*.json"):
        try:
            info = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(info, dict) or not info.get("sessionId"):
            continue
        if pid_alive(info.get("pid")):
            live[info["sessionId"]] = info
    return live


def list_sessions(home: Path, cache: ParseCache) -> list[Session]:
    projects = home / "projects"
    live = read_live_sessions(home)
    sessions: dict[str, Session] = {}

    if projects.is_dir():
        for transcript in projects.glob("*/*.jsonl"):
            try:
                s = cache.get_or_parse(transcript, parse_transcript, PARSER_KEY)
            except OSError as exc:
                log.warning("Could not read %s: %s", transcript, exc)
                continue
            info = live.get(s["session_id"])
            if info is None and not s["last_message"]:
                continue  # empty, closed session: nothing worth showing
            s = {**s, "usage": _with_subagents(s.get("usage") or {}, transcript, cache)}
            sessions[s["session_id"]] = _build(s, info, transcript)

    # A live session may not have written its transcript yet.
    for session_id, info in live.items():
        if session_id not in sessions:
            sessions[session_id] = _build({"session_id": session_id}, info, None)
    return list(sessions.values())


def _with_subagents(usage: dict[str, Any], transcript: Path, cache: ParseCache) -> dict[str, Any]:
    subagents = transcript.with_suffix("") / "subagents"
    if not subagents.is_dir():
        return usage
    total = Usage()
    total.merge(usage)
    for f in subagents.glob("*.jsonl"):
        try:
            total.merge(cache.get_or_parse(f, parse_usage, PARSER_KEY + "-usage"))
        except OSError as exc:
            log.warning("Could not read %s: %s", f, exc)
    return total.as_dict()


def _build(s: dict[str, Any], info: dict[str, Any] | None, transcript: Path | None) -> Session:
    if info is None:
        status = "closed"
    else:
        status = "active" if info.get("status") == "busy" else "idle"
    info = info or {}
    live_ts = ms_to_s(info.get("statusUpdatedAt")) or ms_to_s(info.get("updatedAt"))
    activity = [t for t in (s.get("last_activity"), live_ts) if t]
    title = s.get("title") or info.get("name") or s.get("first_prompt") or "(untitled session)"
    return Session(
        tool="claude",
        session_id=s["session_id"],
        project_path=s.get("cwd")
        or info.get("cwd")
        or (transcript.parent.name if transcript else ""),
        title=clip(title, MAX_TITLE_CHARS),
        status=status,
        last_activity=max(activity) if activity else None,
        started_at=s.get("started_at") or ms_to_s(info.get("startedAt")),
        last_message=s.get("last_message") or "",
        last_message_role=s.get("last_message_role"),
        git_branch=s.get("git_branch"),
        transcript_path=str(transcript) if transcript else None,
        pid=info.get("pid"),
        activity=s.get("activity") or [],
        **usage_fields(s.get("usage")),
    )

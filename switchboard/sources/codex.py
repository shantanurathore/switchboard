"""Codex sessions.

Layout (Codex CLI 0.174):
  <home>/state_<N>.sqlite   `threads` table: one row per session (cwd, name, preview, times,
                            rollout_path, archived, thread_source). WAL mode: open read-only.
  <home>/sessions/YYYY/MM/DD/rollout-<ts>-<threadId>.jsonl
                            transcript entries {type, timestamp, payload}; `event_msg` payloads
                            `task_started` / `task_complete` (with last_agent_message) mark turns.
A background `codex app-server` daemon (pid in <home>/app-server-daemon/daemon.pid) owns the
threads. Ctrl+C in the terminal UI only *detaches*: an unfinished turn keeps running in the
daemon, and `codex resume <id>` reattaches. So:
  active = a turn is in progress (task_started without task_complete) and the daemon is alive,
           whether or not a terminal is attached
  idle   = no turn in progress, but a Codex client process is running in the session's folder
  closed = otherwise
"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
from pathlib import Path
from typing import Any

from ..cache import ParseCache
from ..models import MAX_MESSAGE_CHARS, MAX_TITLE_CHARS, Session, clip
from ..platform import normalize_path, pid_alive
from . import iter_jsonl, looks_like_noise, ms_to_s, parse_iso

log = logging.getLogger(__name__)

PARSER_KEY = "codex-v1"


def find_state_db(home: Path) -> Path | None:
    """Newest `state_<N>.sqlite` (the number is a schema version that Codex bumps)."""
    candidates = []
    for f in home.glob("state_*.sqlite"):
        m = re.fullmatch(r"state_(\d+)\.sqlite", f.name)
        if m:
            candidates.append((int(m.group(1)), f))
    return max(candidates)[1] if candidates else None


def daemon_alive(home: Path) -> bool:
    """Is Codex's background app-server daemon running?"""
    try:
        info = json.loads((home / "app-server-daemon" / "daemon.pid").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    return isinstance(info, dict) and pid_alive(info.get("pid"))


def read_threads(db_path: Path) -> list[dict[str, Any]]:
    uri = db_path.resolve().as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    try:
        conn.row_factory = sqlite3.Row
        return [dict(row) for row in conn.execute("SELECT * FROM threads")]
    finally:
        conn.close()


def _text_of(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            block.get("text", "")
            for block in content
            if isinstance(block, dict)
            and block.get("type") in ("input_text", "output_text", "text")
            and block.get("text")
        )
    return ""


def parse_rollout(path: Path) -> dict[str, Any]:
    """Summarize a rollout: last readable message and whether a turn is in progress."""
    s: dict[str, Any] = {
        "last_message": "",
        "last_message_role": None,
        "turn_open": False,
        "last_activity": None,
    }
    for entry in iter_jsonl(path):
        payload = entry.get("payload")
        if not isinstance(payload, dict):
            continue
        ts = parse_iso(entry.get("timestamp"))
        if ts is not None:
            s["last_activity"] = ts
        kind, sub = entry.get("type"), payload.get("type")
        if kind == "event_msg" and sub == "task_started":
            s["turn_open"] = True
        elif kind == "event_msg" and sub == "task_complete":
            s["turn_open"] = False
            if payload.get("last_agent_message"):
                s["last_message"] = clip(payload["last_agent_message"], MAX_MESSAGE_CHARS)
                s["last_message_role"] = "assistant"
        elif kind == "response_item" and sub == "message":
            role = payload.get("role")
            if role not in ("user", "assistant"):
                continue  # developer / system instructions
            text = _text_of(payload.get("content")).strip()
            if text and not looks_like_noise(text):
                s["last_message"] = clip(text, MAX_MESSAGE_CHARS)
                s["last_message_role"] = role
    return s


def list_sessions(home: Path, cache: ParseCache, client_cwds: set[str]) -> list[Session]:
    db = find_state_db(home)
    if db is None:
        return []
    try:
        threads = read_threads(db)
    except sqlite3.Error as exc:
        log.warning("Could not read Codex state database %s: %s", db, exc)
        return []

    daemon_up = daemon_alive(home)
    sessions: list[Session] = []
    for t in threads:
        if t.get("archived"):
            continue
        if t.get("thread_source") not in (None, "user") or t.get("attached_thread_parent_id"):
            continue  # sub-agent threads
        if not t.get("id"):
            continue

        rollout = Path(t["rollout_path"]) if t.get("rollout_path") else None
        summary: dict[str, Any] = {}
        if rollout is not None and rollout.is_file():
            try:
                summary = cache.get_or_parse(rollout, parse_rollout, PARSER_KEY)
            except OSError as exc:
                log.warning("Could not read %s: %s", rollout, exc)

        cwd = t.get("cwd") or ""
        if summary.get("turn_open") and daemon_up:
            status = "active"  # may be running detached, with no terminal attached
        elif normalize_path(cwd) in client_cwds:
            status = "idle"
        else:
            status = "closed"

        preview = t.get("preview") or t.get("first_user_message") or ""
        title = t.get("name") or t.get("title") or preview or "(untitled session)"
        activity = [
            x
            for x in (
                ms_to_s(t.get("recency_at_ms")),
                ms_to_s(t.get("updated_at_ms")),
                t.get("updated_at") if isinstance(t.get("updated_at"), (int, float)) else None,
                summary.get("last_activity"),
            )
            if x
        ]
        sessions.append(
            Session(
                tool="codex",
                session_id=t["id"],
                project_path=cwd,
                title=clip(title, MAX_TITLE_CHARS),
                status=status,
                last_activity=max(activity) if activity else None,
                started_at=ms_to_s(t.get("created_at_ms")) or t.get("created_at"),
                last_message=summary.get("last_message") or clip(preview, MAX_MESSAGE_CHARS),
                last_message_role=summary.get("last_message_role") or ("user" if preview else None),
                git_branch=t.get("git_branch"),
                transcript_path=str(rollout) if rollout else None,
            )
        )
    return sessions

"""Codex sessions.

Layout (Codex CLI 0.174):
  <home>/state_<N>.sqlite   `threads` table: one row per session (cwd, name, preview, times,
                            rollout_path, archived, thread_source). WAL mode: open read-only.
  <home>/sessions/YYYY/MM/DD/rollout-<ts>-<threadId>.jsonl
                            transcript entries {type, timestamp, payload}; `event_msg` payloads
                            `task_started` / `task_complete` (with last_agent_message) mark turns.
A background `codex app-server` daemon (pid in <home>/app-server-daemon/daemon.pid) owns the
threads. Terminal UIs are clients of it: Ctrl+C only *detaches* (an unfinished turn keeps
running), and several clients can attach to one thread. So:
  active = a turn is in progress (task_started without task_complete) and the daemon is alive,
           whether or not a terminal is attached
  idle   = no turn in progress, but a Codex terminal has this session open
  closed = otherwise
Which session a running `codex` process has open comes from its command line
(`resume <id>`), or, for `codex` / `codex fork <id>`, from the thread created in its folder
after it started. `codex fork` writes the new thread at once, even before any prompt, with
`forked_from_id` in its session_meta; forks with no messages of their own are hidden.
`event_msg` `token_count` payloads carry running totals (`info.total_token_usage`, where
`input_tokens` includes `cached_input_tokens`), the last request's usage (`last_token_usage`),
and the plan's usage limits (`rate_limits`: `primary` ~5-hour and `secondary` weekly windows,
each `used_percent` and `resets_at`). A fork's running total *continues from its parent's*, so
a session's own usage is the increase in the total, starting from (first total - first last).
`turn_context` payloads name the `model` used for the turn; cost is priced per request.
"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
from pathlib import Path
from typing import Any

from ..cache import ParseCache
from ..launch import UUID_RE
from ..models import MAX_MESSAGE_CHARS, MAX_TITLE_CHARS, Session, clip, usage_fields
from ..platform import CodexProcess, normalize_path, pid_alive
from ..pricing import PRICING_VERSION, Usage
from . import activity_spans, iter_jsonl, looks_like_noise, ms_to_s, parse_iso

log = logging.getLogger(__name__)

PARSER_KEY = f"codex-v5+{PRICING_VERSION}"

# Codex subcommands that don't open a session (servers, setup, utilities).
NON_SESSION_COMMANDS = frozenset(
    {
        "app-server",
        "exec-server",
        "mcp-server",
        "mcp",
        "login",
        "logout",
        "completion",
        "sandbox",
        "debug",
        "apply",
        "a",
        "cloud",
        "features",
        "help",
        "agents",
        "responses-api-proxy",
        "stdio-to-uds",
        "generate-ts",
        "generate-json-schema",
    }
)
# Global options that take a value, so the value isn't mistaken for a subcommand.
_VALUE_OPTIONS = frozenset(
    {
        "-c",
        "--config",
        "-m",
        "--model",
        "-p",
        "--profile",
        "-C",
        "--cd",
        "-s",
        "--sandbox",
        "-a",
        "--ask-for-approval",
        "-i",
        "--image",
        "--enable",
        "--disable",
        "--add-dir",
        "--remote",
        "--local-provider",
    }
)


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
        "forked_from": None,
        "message_count": 0,
        "activity": [],
        "usage": None,
        "limits": None,
    }
    times: list[float] = []
    meter = _TokenMeter()
    for entry in iter_jsonl(path):
        payload = entry.get("payload")
        if not isinstance(payload, dict):
            continue
        ts = parse_iso(entry.get("timestamp"))
        if ts is not None:
            s["last_activity"] = ts
            times.append(ts)
        kind, sub = entry.get("type"), payload.get("type")
        if kind == "session_meta":
            s["forked_from"] = payload.get("forked_from_id") or None
        elif kind == "event_msg" and sub == "task_started":
            s["turn_open"] = True
        elif kind == "event_msg" and sub == "task_complete":
            s["turn_open"] = False
            if payload.get("last_agent_message"):
                s["last_message"] = clip(payload["last_agent_message"], MAX_MESSAGE_CHARS)
                s["last_message_role"] = "assistant"
        elif kind == "turn_context":
            meter.model = payload.get("model") or meter.model
        elif kind == "event_msg" and sub == "token_count":
            meter.read(payload)
            limits = _read_limits(payload, ts)
            s["limits"] = limits or s["limits"]
        elif kind == "response_item" and sub == "message":
            role = payload.get("role")
            if role not in ("user", "assistant"):
                continue  # developer / system instructions
            text = _text_of(payload.get("content")).strip()
            if text and not looks_like_noise(text):
                s["message_count"] += 1
                s["last_message"] = clip(text, MAX_MESSAGE_CHARS)
                s["last_message_role"] = role
    s["activity"] = activity_spans(times)
    s["usage"] = meter.usage.as_dict()
    return s


def _num(value: Any) -> int:
    return value if isinstance(value, int) and value > 0 else 0


_TOTAL_FIELDS = ("input_tokens", "cached_input_tokens", "cache_write_input_tokens", "output_tokens")


class _TokenMeter:
    """Prices each request from the increase in Codex's running token total."""

    def __init__(self) -> None:
        self.model: str | None = None
        self.usage = Usage()
        self._prev: tuple[int, ...] | None = None

    def read(self, payload: dict[str, Any]) -> None:
        info = payload.get("info")
        if not isinstance(info, dict) or not isinstance(info.get("total_token_usage"), dict):
            return
        total = tuple(_num(info["total_token_usage"].get(f)) for f in _TOTAL_FIELDS)
        last = (
            info.get("last_token_usage") if isinstance(info.get("last_token_usage"), dict) else {}
        )
        last_t = tuple(_num(last.get(f)) for f in _TOTAL_FIELDS)
        prev = self._prev
        if prev is None or any(t < p for t, p in zip(total, prev, strict=True)):
            # First event (a fork starts from its parent's total) or the total went down.
            prev = tuple(max(t - x, 0) for t, x in zip(total, last_t, strict=True))
        self._prev = total
        inp, cached, write, out = (t - p for t, p in zip(total, prev, strict=True))
        if inp == cached == write == out == 0:
            return  # repeated event
        self.usage.add_openai(
            self.model,
            {
                "input": max(inp - cached - write, 0),
                "cache_read": cached,
                "cache_write": write,
                "output": out,
            },
        )


def _read_limits(payload: dict[str, Any], ts: float | None) -> dict[str, Any] | None:
    limits = payload.get("rate_limits")
    if not isinstance(limits, dict) or ts is None:
        return None
    windows = {}
    for name in ("primary", "secondary"):
        w = limits.get(name)
        if isinstance(w, dict) and isinstance(w.get("used_percent"), (int, float)):
            windows[name] = {
                "used_percent": w["used_percent"],
                "window_minutes": w.get("window_minutes"),
                "resets_at": w.get("resets_at"),
            }
    return {"at": ts, **windows} if windows else None


def read_client_args(
    args: tuple[str, ...] | list[str],
) -> tuple[str, str | None, str | None] | None:
    """What a `codex` command line opens: (mode, session ref, --cd folder), or None.

    mode is "resume" (ref = id or name; None means --last or the picker) or "new" (plain
    `codex [prompt]`, `codex fork <id>`, `codex exec ...`: a thread created after start).
    """
    mode: str | None = None
    ref: str | None = None
    cd: str | None = None
    i = 0
    while i < len(args):
        arg = args[i]
        if arg in _VALUE_OPTIONS:
            if arg in ("-C", "--cd") and i + 1 < len(args):
                cd = args[i + 1]
            i += 2
            continue
        if arg.startswith("--cd="):
            cd = arg.split("=", 1)[1]
        if arg.startswith("-"):
            i += 1
            continue
        if mode is None:
            if arg in NON_SESSION_COMMANDS:
                return None
            mode = "resume" if arg == "resume" else "new"
            if arg not in ("resume", "fork", "exec", "e", "review"):
                break  # a prompt: `codex "fix the tests"`
        elif mode == "resume" and ref is None:
            ref = arg
        i += 1
    return (mode or "new", ref, cd)


def _open_sessions(threads: list[dict[str, Any]], processes: list[CodexProcess]) -> dict[str, int]:
    """Map thread id -> pid of the Codex terminal that has it open."""
    by_cwd: dict[str, list[dict[str, Any]]] = {}
    for t in threads:
        by_cwd.setdefault(normalize_path(t.get("cwd") or ""), []).append(t)
    opened: dict[str, int] = {}
    # Newest process first, so each claims the newest thread created after it started.
    for proc in sorted(processes, key=lambda p: p.started_at, reverse=True):
        parsed = read_client_args(proc.args)
        if parsed is None:
            continue
        mode, ref, cd = parsed
        cwd = proc.cwd if cd is None else normalize_path(Path(proc.cwd, cd))
        here = [t for t in by_cwd.get(cwd, []) if t["id"] not in opened]
        chosen: dict[str, Any] | None = None
        if mode == "resume" and ref:
            chosen = next((t for t in threads if t["id"] == ref), None)
            if chosen is None and not UUID_RE.match(ref):  # resumed by name
                chosen = next((t for t in here if t.get("name") == ref), None)
        elif mode == "resume":  # --last or the picker: best guess is the latest in this folder
            chosen = max(here, key=lambda t: t.get("updated_at_ms") or 0, default=None)
        else:
            since_ms = (proc.started_at - 2) * 1000
            newer = [t for t in here if (t.get("created_at_ms") or 0) >= since_ms]
            chosen = max(newer, key=lambda t: t.get("created_at_ms") or 0, default=None)
        if chosen is not None:
            opened.setdefault(chosen["id"], proc.pid)
    return opened


def list_sessions(home: Path, cache: ParseCache, processes: list[CodexProcess]) -> list[Session]:
    db = find_state_db(home)
    if db is None:
        return []
    try:
        threads = read_threads(db)
    except sqlite3.Error as exc:
        log.warning("Could not read Codex state database %s: %s", db, exc)
        return []

    threads = [
        t
        for t in threads
        if t.get("id")
        and not t.get("archived")
        and t.get("thread_source") in (None, "user")
        and not t.get("attached_thread_parent_id")  # sub-agent threads
    ]
    daemon_up = daemon_alive(home)
    opened = _open_sessions(threads, processes)
    sessions: list[Session] = []
    for t in threads:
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
        elif t["id"] in opened:
            status = "idle"
        else:
            status = "closed"
        if status == "closed" and summary.get("forked_from") and not summary.get("message_count"):
            continue  # a fork that was opened but never used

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
                pid=opened.get(t["id"]),
                forked_from=summary.get("forked_from"),
                activity=summary.get("activity") or [],
                limits=summary.get("limits"),
                **usage_fields(summary.get("usage")),
            )
        )
    return sessions

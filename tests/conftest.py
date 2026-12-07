"""Builders for fake Claude Code / Codex data folders. All data here is synthetic."""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

import psutil
import pytest

from switchboard.cache import ParseCache


def dead_pid() -> int:
    pid = 999_999
    while psutil.pid_exists(pid):
        pid -= 1
    return pid


def write_jsonl(path: Path, entries: list[dict], trailing: str = "") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for e in entries:
            f.write(json.dumps(e) + "\n")
        f.write(trailing)
    return path


def claude_msg(kind: str, content, ts: str, cwd: str = "/work/alpha", **extra) -> dict:
    return {
        "type": kind,
        "timestamp": ts,
        "cwd": cwd,
        "gitBranch": "main",
        "sessionId": "x",
        "message": {"role": kind, "content": content},
        **extra,
    }


CODEX_THREAD_COLUMNS = (
    "id",
    "rollout_path",
    "created_at",
    "updated_at",
    "cwd",
    "title",
    "name",
    "preview",
    "first_user_message",
    "archived",
    "thread_source",
    "attached_thread_parent_id",
    "created_at_ms",
    "updated_at_ms",
    "recency_at_ms",
    "git_branch",
)


def make_codex_db(home: Path, threads: list[dict]) -> Path:
    home.mkdir(parents=True, exist_ok=True)
    db = home / "state_5.sqlite"
    conn = sqlite3.connect(db)
    conn.execute(f"CREATE TABLE threads ({', '.join(CODEX_THREAD_COLUMNS)})")
    for t in threads:
        row = {c: t.get(c) for c in CODEX_THREAD_COLUMNS}
        conn.execute(
            f"INSERT INTO threads VALUES ({', '.join('?' * len(row))})", tuple(row.values())
        )
    conn.commit()
    conn.close()
    return db


def make_codex_daemon(home: Path, pid: int) -> None:
    d = home / "app-server-daemon"
    d.mkdir(parents=True, exist_ok=True)
    (d / "daemon.pid").write_text(json.dumps({"pid": pid}), encoding="utf-8")


@pytest.fixture
def cache() -> ParseCache:
    return ParseCache()


@pytest.fixture
def live_pid() -> int:
    return os.getpid()

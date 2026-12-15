"""Briefing: where each project left off, from its progress.md and git state. No AI involved.

progress.md (newest session at the top) is the agents' own status report. From it we take:
  * the latest session (the first `## ` section that isn't the open-items list): its heading and
    the labelled parts Done, Next, Decisions, Learned and "Waiting on Shan";
  * the unchecked `- [ ]` items in the open-items section.
Labels are matched loosely because projects write them in different ways:
  `**Done:** text`, `**Done**` followed by bullets, and `- **Done** · text`.

Git: `git status` with --no-optional-locks so it never writes to the repo's index (a plain
`git status` may refresh it), plus the last commit. Both are cached for a few seconds; progress.md
is re-parsed only when its size or modified time changes.
"""

from __future__ import annotations

import re
import threading
import time
from pathlib import Path
from typing import Any

from . import platform
from .context import entries

GIT_TTL = 15.0  # seconds a git result is reused
MAX_ITEM_CHARS = 280
MAX_ITEMS = 5

_LABELS = {
    "done": "done",
    "next": "next",
    "next steps": "next",
    "decisions": "decisions",
    "decision": "decisions",
    "decided": "decisions",
    "learned": "learned",
    "discoveries": "learned",
    "waiting on shan": "waiting",
    "waiting on you": "waiting",
    "waiting on me": "waiting",
}
# Optional bullet, **Label** or **Label:**, an optional ":"/"·"/"—" separator, then the text.
_MARKER = re.compile(
    r"^\s*(?:[-*]\s+)?\*\*([A-Za-z][A-Za-z ']{0,30}?):?\*\*\s*:?\s*(?:[·—–-]\s*)?(.*)$"
)
_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_OPEN_SECTION = re.compile(r"open items|next steps|to-?do|backlog", re.I)
_BULLET = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.*)$")
_TASK = re.compile(r"^\s*[-*+]\s+\[([ xX])\]\s+(.*)$")
_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")

_lock = threading.Lock()
_progress_cache: dict[str, tuple[tuple[float, int], dict[str, Any] | None]] = {}
_git_cache: dict[str, tuple[float, dict[str, Any] | None]] = {}


def _clean(text: str) -> str:
    text = _LINK.sub(r"\1", text)
    text = text.replace("**", "").replace("__", "").strip()
    text = re.sub(r"(?<![\w*])\*(\S[^*]*?)\*(?![\w*])", r"\1", text)  # *italic*
    return text if len(text) <= MAX_ITEM_CHARS else text[: MAX_ITEM_CHARS - 1].rstrip() + "…"


def _sections(text: str) -> list[tuple[str, list[str]]]:
    """Split into level-2 sections: [(heading, lines)]. Text before the first `## ` is dropped."""
    out: list[tuple[str, list[str]]] = []
    for line in text.splitlines():
        m = _HEADING.match(line)
        if m and len(m.group(1)) == 2:
            out.append((m.group(2), []))
        elif out:
            out[-1][1].append(line)
    return out


def _labelled(lines: list[str]) -> dict[str, list[str]]:
    """Collect the items under each known label in one session section."""
    parts: dict[str, list[str]] = {}
    current: list[str] | None = None
    for line in lines:
        if _HEADING.match(line) or line.strip() in ("---", "***"):
            current = None
            continue
        m = _MARKER.match(line)
        if m:
            key = _LABELS.get(m.group(1).strip().lower())
            current = parts.setdefault(key, []) if key else None
            if current is not None and m.group(2).strip():
                current.append(m.group(2))
            continue
        if current is None or not line.strip():
            continue
        b = _BULLET.match(line)
        if b and len(line) - len(line.lstrip()) < 2:
            current.append(b.group(1))
        elif current:
            current[-1] += " " + line.strip()  # wrapped line or nested bullet: same item
        else:
            current.append(line.strip())
    return {k: [_clean(i) for i in v if _clean(i)] for k, v in parts.items()}


def _open_items(lines: list[str]) -> list[str]:
    """The unchecked `- [ ]` items, with their wrapped continuation lines."""
    items: list[list] = []  # [done, text]
    for line in lines:
        m = _TASK.match(line)
        if m:
            items.append([m.group(1) != " ", m.group(2)])
        elif items and line.startswith((" ", "\t")) and line.strip() and not _BULLET.match(line):
            items[-1][1] += " " + line.strip()
    return [_clean(text) for done, text in items if not done]


def parse_progress(text: str) -> dict[str, Any]:
    sections = _sections(text)
    open_lines = next((lines for h, lines in sections if _OPEN_SECTION.search(h)), [])
    latest = next(((h, lines) for h, lines in sections if not _OPEN_SECTION.search(h)), None)
    open_items = _open_items(open_lines)
    parts = _labelled(latest[1]) if latest else {}
    waiting = " ".join(parts.get("waiting", [])) or None
    return {
        "heading": _clean(latest[0]) if latest else None,
        "waiting": waiting,
        "done": parts.get("done", [])[:MAX_ITEMS],
        "next": parts.get("next", [])[:MAX_ITEMS],
        "decisions": parts.get("decisions", [])[:MAX_ITEMS],
        "open_items": open_items[:MAX_ITEMS],
        "open_count": len(open_items),
    }


def progress_summary(project: Path) -> dict[str, Any] | None:
    path = entries(project).get("progress.md")
    if path is None:
        return None
    try:
        stat = path.stat()
    except OSError:
        return None
    key = (stat.st_mtime, stat.st_size)
    with _lock:
        hit = _progress_cache.get(str(path))
    if hit and hit[0] == key:
        return hit[1]
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
        summary = {**parse_progress(text), "mtime": stat.st_mtime}
    except OSError:
        summary = None
    with _lock:
        _progress_cache[str(path)] = (key, summary)
    return summary


def parse_git_status(out: str) -> dict[str, Any]:
    lines = out.splitlines()
    head = lines[0][3:] if lines and lines[0].startswith("## ") else ""
    branch, ahead, behind, upstream = None, 0, 0, False
    if head.startswith("No commits yet on "):
        branch = head.removeprefix("No commits yet on ")
    elif not head.startswith("HEAD (no branch)"):
        name, _, rest = head.partition("...")
        branch = name or None
        upstream = bool(rest)
        if m := re.search(r"ahead (\d+)", rest):
            ahead = int(m.group(1))
        if m := re.search(r"behind (\d+)", rest):
            behind = int(m.group(1))
    changed = [line for line in lines[1:] if line.strip()]
    return {
        "branch": branch,
        "changed": len(changed),
        "untracked": sum(1 for line in changed if line.startswith("??")),
        "ahead": ahead,
        "behind": behind,
        "upstream": upstream,
    }


def git_summary(project: Path) -> dict[str, Any] | None:
    now = time.monotonic()
    with _lock:
        hit = _git_cache.get(str(project))
    if hit and now - hit[0] < GIT_TTL:
        return hit[1]
    result = None
    if (project / ".git").exists():
        git = ("--no-optional-locks",)
        status = platform.run_git(project, *git, "status", "--porcelain=v1", "--branch")
        if status is not None:
            result = parse_git_status(status)
            log = platform.run_git(project, *git, "log", "-1", "--format=%ct%x09%s")
            if log and "\t" in log:
                ts, _, subject = log.strip().partition("\t")
                result["last_commit"] = {"at": float(ts), "subject": _clean(subject)}
    with _lock:
        _git_cache[str(project)] = (now, result)
    return result


def briefing(projects: set[str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for path in projects:
        folder = Path(path)
        if not folder.is_dir():
            continue
        out[path] = {"progress": progress_summary(folder), "git": git_summary(folder)}
    return {"projects": out}

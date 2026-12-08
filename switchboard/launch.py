"""Builds the command line for starting or resuming a Claude Code / Codex session.

Only the `claude` and `codex` programs can ever be started, always without a shell,
and every argument is either fixed or validated (session ids must be UUIDs).
"""

from __future__ import annotations

import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from .platform import known_tool_locations

Tool = Literal["claude", "codex"]
Mode = Literal["new", "resume", "fork"]
TOOLS: tuple[Tool, ...] = ("claude", "codex")
MODES: tuple[Mode, ...] = ("new", "resume", "fork")

UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)

# Environment variables set *by* a running Claude Code session. If Switchboard itself was
# started from inside Claude Code, passing these on could confuse the child CLI.
_STRIP_ENV = ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT")


class LaunchError(ValueError):
    """The request can't be turned into a safe command."""


@dataclass(frozen=True)
class LaunchSpec:
    tool: Tool
    mode: Mode
    argv: list[str]
    cwd: str
    session_id: str | None  # the session being resumed / forked


def find_executable(tool: str) -> str | None:
    """Locate a CLI: $SWITCHBOARD_<TOOL>_BIN, then PATH, then known install locations."""
    override = os.environ.get(f"SWITCHBOARD_{tool.upper()}_BIN")
    if override:
        return override if Path(override).is_file() else None
    found = shutil.which(tool)
    if found:
        return found
    for candidate in known_tool_locations(tool):
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


def build(tool: str, mode: str, cwd: str, session_id: str | None = None) -> LaunchSpec:
    if tool not in TOOLS:
        raise LaunchError(f"Unknown tool: {tool!r}")
    if mode not in MODES:
        raise LaunchError(f"Unknown mode: {mode!r}")
    if not cwd or not Path(cwd).is_dir():
        raise LaunchError(f"Project folder does not exist: {cwd}")
    if mode in ("resume", "fork"):
        if not session_id or not UUID_RE.match(session_id):
            raise LaunchError("A valid session id is required to resume or fork")
    else:
        session_id = None

    exe = find_executable(tool)
    if exe is None:
        raise LaunchError(
            f"Could not find the `{tool}` program. Install it, add it to PATH, "
            f"or set SWITCHBOARD_{tool.upper()}_BIN to its full path."
        )

    if tool == "claude":
        args = {
            "new": [],
            "resume": ["--resume", session_id],
            "fork": ["--resume", session_id, "--fork-session"],
        }
    else:
        args = {"new": [], "resume": ["resume", session_id], "fork": ["fork", session_id]}
    return LaunchSpec(tool, mode, [exe, *args[mode]], str(Path(cwd)), session_id)  # type: ignore[arg-type]


def child_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in _STRIP_ENV}
    env["TERM"] = "xterm-256color"
    env["COLORTERM"] = "truecolor"
    return env

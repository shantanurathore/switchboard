"""Everything that differs between Windows and macOS/Linux lives here.

Keep `sys.platform` checks in this module so the rest of the code stays OS-agnostic.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

import psutil

log = logging.getLogger(__name__)

APP_NAME = "Switchboard"


def claude_home() -> Path:
    """Claude Code's data folder (`~/.claude`, or $CLAUDE_CONFIG_DIR)."""
    override = os.environ.get("CLAUDE_CONFIG_DIR")
    return Path(override).expanduser() if override else Path.home() / ".claude"


def codex_home() -> Path:
    """Codex's data folder (`~/.codex`, or $CODEX_HOME)."""
    override = os.environ.get("CODEX_HOME")
    return Path(override).expanduser() if override else Path.home() / ".codex"


def app_data_dir() -> Path:
    """Per-user folder for Switchboard's own files (cache). Never inside the repo."""
    override = os.environ.get("SWITCHBOARD_DATA_DIR")
    if override:
        return Path(override).expanduser()
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / APP_NAME
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_NAME
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / APP_NAME.lower()


def normalize_path(path: str | os.PathLike[str] | None) -> str:
    """Comparable form of a path: absolute, symlinks resolved, case-folded on Windows."""
    if not path:
        return ""
    try:
        resolved = os.path.realpath(os.fspath(path))
    except (OSError, ValueError):
        resolved = os.fspath(path)
    return os.path.normcase(resolved)


def pid_alive(pid: int | None) -> bool:
    if not pid or pid <= 0:
        return False
    try:
        proc = psutil.Process(pid)
        return proc.is_running() and proc.status() != psutil.STATUS_ZOMBIE
    except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
        return False


def spawn_pty(argv: list[str], cwd: str, env: dict[str, str], rows: int, cols: int):
    """Start `argv` in a new pseudo-terminal using this OS's backend."""
    if sys.platform == "win32":
        from .terminal.pty_windows import WindowsPty

        return WindowsPty(argv, cwd, env, rows, cols)
    from .terminal.pty_posix import PosixPty

    return PosixPty(argv, cwd, env, rows, cols)


def known_tool_locations(tool: str) -> list[Path]:
    """Install locations to try when a CLI isn't on PATH (checked in order)."""
    home = Path.home()
    if sys.platform == "win32":
        appdata = Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming")
        localappdata = Path(os.environ.get("LOCALAPPDATA") or home / "AppData" / "Local")
        return {
            "claude": [
                home / ".local" / "bin" / "claude.exe",  # native installer
                appdata / "npm" / "claude.cmd",  # npm global install
            ],
            "codex": [
                appdata / "npm" / "codex.cmd",
                localappdata / "Programs" / "codex" / "codex.exe",
            ],
        }.get(tool, [])
    return {
        "claude": [
            home / ".local" / "bin" / "claude",
            home / ".claude" / "local" / "claude",
            Path("/opt/homebrew/bin/claude"),
            Path("/usr/local/bin/claude"),
        ],
        "codex": [
            # Codex bundled inside the ChatGPT desktop app (the only Codex on some Macs)
            Path(
                "/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex"
            ),
            home / ".local" / "bin" / "codex",
            Path("/opt/homebrew/bin/codex"),
            Path("/usr/local/bin/codex"),
        ],
    }.get(tool, [])


def codex_client_cwds() -> set[str]:
    """Working folders of running Codex client processes (terminal UI / exec).

    Codex's background `app-server` daemon is excluded: it keeps sessions loaded after
    the user quits, so it says nothing about whether a session is open.
    """
    cwds: set[str] = set()
    for proc in psutil.process_iter(["name", "cmdline"]):
        try:
            name = (proc.info.get("name") or "").lower()
            cmdline = proc.info.get("cmdline") or []
            if "codex" not in name and not any(
                Path(arg).stem.lower() == "codex" for arg in cmdline[:2]
            ):
                continue
            if "app-server" in cmdline:
                continue
            cwd = proc.cwd()
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess, OSError):
            continue
        if cwd and normalize_path(cwd) not in {normalize_path("/"), normalize_path(Path.home())}:
            cwds.add(normalize_path(cwd))
    return cwds

"""Everything that differs between Windows and macOS/Linux lives here.

Keep `sys.platform` checks in this module so the rest of the code stays OS-agnostic.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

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


def open_folder(path: Path) -> None:
    """Show a folder in the file manager (Finder, Explorer, Linux default). No shell involved."""
    if sys.platform == "win32":
        os.startfile(path)  # type: ignore[attr-defined]  # opens folders in Explorer
        return
    opener = "open" if sys.platform == "darwin" else "xdg-open"
    subprocess.Popen(
        [opener, str(path)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def run_git(cwd: Path, *args: str, timeout: float = 5.0) -> str | None:
    """Run a read-only git command in `cwd`; return stdout, or None if git is missing or fails.

    On Windows, CREATE_NO_WINDOW stops a console window flashing up for each call.
    """
    git = shutil.which("git")
    if git is None:
        return None
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0  # type: ignore[attr-defined]
    try:
        done = subprocess.run(
            [git, *args],
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            stdin=subprocess.DEVNULL,
            creationflags=flags,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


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


@dataclass(frozen=True)
class CodexProcess:
    """A running `codex` process. What its arguments mean is decided in sources/codex.py."""

    pid: int
    cwd: str  # normalized
    args: tuple[str, ...]  # command-line arguments after the codex program itself
    started_at: float  # epoch seconds


def _program_stem(arg: str) -> str:
    """`C:\\npm\\codex.js` or `/usr/bin/codex` -> `codex`, whichever OS we're on."""
    return PurePosixPath(arg.replace("\\", "/")).stem.lower()


def _codex_arg_index(name: str, cmdline: list[str]) -> int | None:
    """Index of the codex program in a command line (`codex ...`, or `node codex.js ...`)."""
    for i, arg in enumerate(cmdline[:2]):
        if _program_stem(arg) == "codex":
            return i
    if not cmdline and _program_stem(name) == "codex":
        return -1  # command line not readable; arguments unknown
    return None


def codex_processes() -> list[CodexProcess]:
    """Every running Codex process with its folder, arguments and start time.

    A wrapper that starts the real binary (npm's `node codex.js` on Windows) would show up
    twice, so a process whose parent is also a Codex process is left out.
    """
    found: dict[int, tuple[int | None, CodexProcess]] = {}
    for proc in psutil.process_iter(["pid", "ppid", "name", "cmdline", "create_time"]):
        try:
            info = proc.info
            cmdline = info.get("cmdline") or []
            index = _codex_arg_index(info.get("name") or "", cmdline)
            if index is None:
                continue
            cwd = proc.cwd()
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess, OSError):
            continue
        if not cwd:
            continue
        found[info["pid"]] = (
            info.get("ppid"),
            CodexProcess(
                pid=info["pid"],
                cwd=normalize_path(cwd),
                args=tuple(cmdline[index + 1 :]) if index >= 0 else (),
                started_at=float(info.get("create_time") or 0.0),
            ),
        )
    return [process for parent, process in found.values() if parent not in found]

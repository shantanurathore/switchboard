"""In-browser terminals: a PTY per running CLI, streamed to xterm.js over a WebSocket."""

from __future__ import annotations

from typing import Protocol


class Pty(Protocol):
    """What the terminal manager needs from an OS pseudo-terminal.

    Implementations: `pty_posix.PosixPty` (macOS/Linux) and `pty_windows.WindowsPty`.
    Pick one with `switchboard.platform.spawn_pty`; don't import them directly.
    """

    @property
    def pid(self) -> int: ...

    def read(self) -> bytes:
        """Block until output is available. Returns b"" once the process has exited."""
        ...

    def write(self, data: bytes) -> None: ...

    def resize(self, rows: int, cols: int) -> None: ...

    def is_alive(self) -> bool: ...

    def exit_code(self) -> int | None: ...

    def terminate(self) -> None:
        """Ask the process to exit, then force it if it doesn't."""
        ...

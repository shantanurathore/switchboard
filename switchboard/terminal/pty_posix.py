"""PTY backend for macOS and Linux, built on `ptyprocess`."""

from __future__ import annotations

from ptyprocess import PtyProcess

READ_SIZE = 64 * 1024


class PosixPty:
    def __init__(self, argv: list[str], cwd: str, env: dict[str, str], rows: int, cols: int):
        self._proc = PtyProcess.spawn(argv, cwd=cwd, env=env, dimensions=(rows, cols))

    @property
    def pid(self) -> int:
        return self._proc.pid

    def read(self) -> bytes:
        try:
            return self._proc.read(READ_SIZE)
        except EOFError:
            return b""

    def write(self, data: bytes) -> None:
        self._proc.write(data)

    def resize(self, rows: int, cols: int) -> None:
        self._proc.setwinsize(rows, cols)

    def is_alive(self) -> bool:
        return self._proc.isalive()

    def exit_code(self) -> int | None:
        if self._proc.isalive():
            return None
        return (
            self._proc.exitstatus if self._proc.exitstatus is not None else self._proc.signalstatus
        )

    def terminate(self) -> None:
        # SIGHUP, then SIGINT, then (force) SIGKILL, like closing a terminal window.
        try:
            self._proc.terminate(force=True)
        except OSError:
            pass

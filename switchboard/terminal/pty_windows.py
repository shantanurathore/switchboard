"""PTY backend for Windows, built on `pywinpty` (ConPTY).

Not yet tested on a real Windows machine; see progress.md.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from winpty import PtyProcess  # type: ignore[import-not-found]

READ_SIZE = 64 * 1024


class WindowsPty:
    def __init__(self, argv: list[str], cwd: str, env: dict[str, str], rows: int, cols: int):
        if Path(argv[0]).suffix.lower() in (".cmd", ".bat"):
            # npm installs CLIs as .cmd shims, which must run through cmd.exe.
            argv = [os.environ.get("COMSPEC", "cmd.exe"), "/c", *argv]
        cmdline = subprocess.list2cmdline(argv)
        self._proc = PtyProcess.spawn(cmdline, cwd=cwd, env=env, dimensions=(rows, cols))

    @property
    def pid(self) -> int:
        return self._proc.pid

    def read(self) -> bytes:
        try:
            # pywinpty returns already-decoded text; re-encode so both backends return bytes.
            return self._proc.read(READ_SIZE).encode("utf-8", errors="replace")
        except EOFError:
            return b""

    def write(self, data: bytes) -> None:
        self._proc.write(data.decode("utf-8", errors="replace"))

    def resize(self, rows: int, cols: int) -> None:
        self._proc.setwinsize(rows, cols)

    def is_alive(self) -> bool:
        return self._proc.isalive()

    def exit_code(self) -> int | None:
        return None if self._proc.isalive() else self._proc.exitstatus

    def terminate(self) -> None:
        try:
            self._proc.terminate(force=True)
        except OSError:
            pass

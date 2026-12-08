"""Keeps track of running terminals and fans their output out to connected browsers.

Each terminal has one reader thread (PTY reads block) that hands output to the asyncio
event loop. Output is also kept in a scrollback buffer, so a browser that reconnects
(e.g. after closing the tab) sees recent history. Terminals outlive browser
connections; they end when the process exits, when closed, or when the server stops.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from ..launch import LaunchSpec, child_env
from ..platform import spawn_pty
from . import Pty

log = logging.getLogger(__name__)

SCROLLBACK_BYTES = 512 * 1024
EXITED = None  # sentinel put on subscriber queues when the process ends

Spawner = Callable[[list[str], str, dict[str, str], int, int], Pty]


@dataclass
class Terminal:
    id: str
    spec: LaunchSpec
    pty: Pty
    created_at: float
    scrollback: bytearray = field(default_factory=bytearray)
    subscribers: set[asyncio.Queue] = field(default_factory=set)
    exited: bool = False
    exit_code: int | None = None

    def info(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "tool": self.spec.tool,
            "mode": self.spec.mode,
            # Only a resumed terminal runs the session it was started with. New sessions and forks
            # get their own id once the CLI writes it; the API fills that in by process id.
            "session_id": self.spec.session_id if self.spec.mode == "resume" else None,
            "source_session_id": self.spec.session_id,
            "project_path": self.spec.cwd,
            "pid": self.pty.pid,
            "created_at": self.created_at,
            "exited": self.exited,
            "exit_code": self.exit_code,
            "attached": len(self.subscribers),
        }


class TerminalManager:
    def __init__(self, spawner: Spawner = spawn_pty) -> None:
        self._spawner = spawner
        self._terminals: dict[str, Terminal] = {}
        self._loop: asyncio.AbstractEventLoop | None = None

    # ----- lifecycle -----

    def start(self, spec: LaunchSpec, rows: int = 30, cols: int = 100) -> Terminal:
        """Spawn the process. Must be called from the event loop thread."""
        self._loop = asyncio.get_running_loop()
        pty = self._spawner(spec.argv, spec.cwd, child_env(), rows, cols)
        term = Terminal(id=uuid.uuid4().hex[:12], spec=spec, pty=pty, created_at=time.time())
        self._terminals[term.id] = term
        threading.Thread(
            target=self._read_loop, args=(term,), name=f"pty-{term.id}", daemon=True
        ).start()
        log.info("Started terminal %s: %s %s (pid %s)", term.id, spec.tool, spec.mode, pty.pid)
        return term

    def close(self, term_id: str) -> bool:
        term = self._terminals.pop(term_id, None)
        if term is None:
            return False
        term.pty.terminate()
        return True

    def close_all(self) -> None:
        for term_id in list(self._terminals):
            self.close(term_id)

    # ----- queries -----

    def get(self, term_id: str) -> Terminal | None:
        return self._terminals.get(term_id)

    def list(self) -> list[Terminal]:
        return list(self._terminals.values())

    def find_running(self, tool: str, session_id: str) -> Terminal | None:
        """A live terminal that's resuming exactly this session, if any."""
        for term in self._terminals.values():
            if (
                not term.exited
                and term.spec.tool == tool
                and term.spec.mode == "resume"
                and term.spec.session_id == session_id
            ):
                return term
        return None

    def owned_pids(self) -> set[int]:
        return {t.pty.pid for t in self._terminals.values() if not t.exited}

    # ----- I/O -----

    def attach(self, term: Terminal) -> tuple[bytes, asyncio.Queue]:
        queue: asyncio.Queue = asyncio.Queue()
        term.subscribers.add(queue)
        return bytes(term.scrollback), queue

    def detach(self, term: Terminal, queue: asyncio.Queue) -> None:
        term.subscribers.discard(queue)

    def write(self, term: Terminal, data: bytes) -> None:
        if not term.exited:
            term.pty.write(data)

    def resize(self, term: Terminal, rows: int, cols: int) -> None:
        if not term.exited and 0 < rows < 1000 and 0 < cols < 1000:
            term.pty.resize(rows, cols)

    def _read_loop(self, term: Terminal) -> None:
        loop = self._loop
        assert loop is not None
        while True:
            try:
                data = term.pty.read()
            except OSError:
                data = b""
            if not data:
                break
            loop.call_soon_threadsafe(self._publish, term, data)
        for _ in range(50):  # output closed; give the process a moment to be reaped
            if not term.pty.is_alive():
                break
            time.sleep(0.02)
        loop.call_soon_threadsafe(self._mark_exited, term, term.pty.exit_code())

    def _publish(self, term: Terminal, data: bytes) -> None:
        term.scrollback += data
        overflow = len(term.scrollback) - SCROLLBACK_BYTES
        if overflow > 0:
            del term.scrollback[:overflow]
        for queue in term.subscribers:
            queue.put_nowait(data)

    def _mark_exited(self, term: Terminal, exit_code: int | None) -> None:
        term.exited = True
        term.exit_code = exit_code
        log.info("Terminal %s exited (code %s)", term.id, term.exit_code)
        for queue in term.subscribers:
            queue.put_nowait(EXITED)

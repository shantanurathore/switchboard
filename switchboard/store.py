"""Holds the current session list and keeps it fresh in a background thread."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .cache import ParseCache
from .platform import CodexProcess, codex_processes
from .sources import claude, codex

log = logging.getLogger(__name__)


class SessionStore:
    """Rebuilds the session list on file changes (via `wake()`) and on a slow timer.

    The timer catches changes that don't touch any file, such as a process exiting.
    `version` goes up only when the list actually changes, so clients can poll it cheaply.
    """

    def __init__(
        self,
        claude_home: Path,
        codex_home: Path,
        cache: ParseCache,
        poll_interval: float = 5.0,
        codex_processes: Callable[[], list[CodexProcess]] = codex_processes,
    ) -> None:
        self.claude_home = claude_home
        self.codex_home = codex_home
        self.cache = cache
        self.poll_interval = poll_interval
        self._codex_processes = codex_processes
        self._lock = threading.Lock()
        self._sessions: list[dict[str, Any]] = []
        self._version = 0
        self._generated_at: float | None = None
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def version(self) -> int:
        return self._version

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "version": self._version,
                "generated_at": self._generated_at,
                "sessions": list(self._sessions),
            }

    def find(self, tool: str, session_id: str) -> dict[str, Any] | None:
        with self._lock:
            return next(
                (s for s in self._sessions if s["tool"] == tool and s["session_id"] == session_id),
                None,
            )

    def refresh(self) -> None:
        sessions = []
        try:
            sessions += claude.list_sessions(self.claude_home, self.cache)
        except Exception:
            log.exception("Failed to read Claude Code sessions")
        try:
            sessions += codex.list_sessions(self.codex_home, self.cache, self._codex_processes())
        except Exception:
            log.exception("Failed to read Codex sessions")

        sessions.sort(key=lambda s: s.last_activity or 0, reverse=True)
        data = [s.to_dict() for s in sessions]
        with self._lock:
            self._generated_at = time.time()
            if data != self._sessions:
                self._sessions = data
                self._version += 1

    def wake(self) -> None:
        """Ask for a refresh soon (called from file-watcher events)."""
        self._wake.set()

    def start(self) -> None:
        self.refresh()
        self._thread = threading.Thread(target=self._run, name="session-store", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread:
            self._thread.join(timeout=5)

    def _run(self) -> None:
        while not self._stop.is_set():
            if self._wake.wait(timeout=self.poll_interval):
                time.sleep(0.3)  # let a burst of file events settle into one refresh
            self._wake.clear()
            if self._stop.is_set():
                break
            self.refresh()

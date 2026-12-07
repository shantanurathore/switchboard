"""Watches the Claude Code and Codex folders and nudges the store when something changes."""

from __future__ import annotations

import logging
from pathlib import Path

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from .store import SessionStore

log = logging.getLogger(__name__)


class _Handler(FileSystemEventHandler):
    def __init__(self, store: SessionStore, only_suffixes: tuple[str, ...] | None = None) -> None:
        self.store = store
        self.only_suffixes = only_suffixes

    def on_any_event(self, event: FileSystemEvent) -> None:
        if event.is_directory:
            return
        path = str(event.src_path)
        if self.only_suffixes and not path.endswith(self.only_suffixes):
            return
        self.store.wake()


def start_watcher(store: SessionStore) -> Observer:
    observer = Observer()
    everything = _Handler(store)
    watches = [
        (store.claude_home / "projects", everything, True),
        (store.claude_home / "sessions", everything, False),
        (store.codex_home / "sessions", everything, True),
        # Codex's home folder churns constantly (logs, caches); only react to the
        # state database, whose latest writes land in the -wal file.
        (store.codex_home, _Handler(store, (".sqlite", ".sqlite-wal")), False),
    ]
    for path, handler, recursive in watches:
        if Path(path).is_dir():
            observer.schedule(handler, str(path), recursive=recursive)
        else:
            log.info("Not watching %s (folder does not exist)", path)
    observer.daemon = True
    observer.start()
    return observer

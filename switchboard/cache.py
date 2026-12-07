"""SQLite cache of parsed transcript summaries, so unchanged files are never re-read."""

from __future__ import annotations

import json
import sqlite3
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

Parser = Callable[[Path], dict[str, Any]]


class ParseCache:
    """Maps (file path, size, mtime, parser version) -> parsed summary."""

    def __init__(self, db_path: Path | None = None) -> None:
        if db_path is not None:
            db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(
            str(db_path) if db_path else ":memory:", check_same_thread=False
        )
        self._conn.execute(
            """CREATE TABLE IF NOT EXISTS parsed (
                   path TEXT PRIMARY KEY,
                   parser TEXT NOT NULL,
                   mtime_ns INTEGER NOT NULL,
                   size INTEGER NOT NULL,
                   data TEXT NOT NULL
               )"""
        )
        self._conn.commit()

    def get_or_parse(self, path: Path, parser: Parser, parser_key: str) -> dict[str, Any]:
        """Return the cached summary for `path`, re-parsing only if the file changed."""
        st = path.stat()
        key = str(path)
        with self._lock:
            row = self._conn.execute(
                "SELECT data FROM parsed "
                "WHERE path = ? AND parser = ? AND mtime_ns = ? AND size = ?",
                (key, parser_key, st.st_mtime_ns, st.st_size),
            ).fetchone()
        if row:
            return json.loads(row[0])
        data = parser(path)
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO parsed (path, parser, mtime_ns, size, data) "
                "VALUES (?, ?, ?, ?, ?)",
                (key, parser_key, st.st_mtime_ns, st.st_size, json.dumps(data)),
            )
            self._conn.commit()
        return data

    def close(self) -> None:
        with self._lock:
            self._conn.close()

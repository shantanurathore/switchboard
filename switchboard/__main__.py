"""Entry point: `python -m switchboard` (or the `switchboard` command)."""

from __future__ import annotations

import argparse
import logging
import threading
import webbrowser

import uvicorn

from . import __version__
from .api import create_app
from .cache import ParseCache
from .platform import app_data_dir, claude_home, codex_home
from .store import SessionStore

HOST = "127.0.0.1"  # localhost only, by design


def main() -> None:
    parser = argparse.ArgumentParser(prog="switchboard", description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true", help="don't open a browser tab")
    parser.add_argument("--version", action="version", version=f"switchboard {__version__}")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    cache = ParseCache(app_data_dir() / "cache.sqlite")
    store = SessionStore(claude_home(), codex_home(), cache)
    app = create_app(store)

    url = f"http://{HOST}:{args.port}/"
    print(f"Switchboard running at {url}  (Ctrl+C to stop)")
    if not args.no_browser:
        threading.Timer(1.0, webbrowser.open, args=(url,)).start()
    uvicorn.run(app, host=HOST, port=args.port, log_level="warning", timeout_graceful_shutdown=2)


if __name__ == "__main__":
    main()

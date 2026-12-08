# Changes log

A record of every code change, kept alongside git history. Newest entry at the top.

Entry format:
```
### YYYY-MM-DD: <short title>
- **Files:** ...
- **What:** ...
- **Why:** ...
- **Commit:** <hash> (or "uncommitted")
```

---

### 2026-12-07: Security doc, overview doc, anti-clickjacking headers
- **Files:** new `SECURITY.md`, `docs/OVERVIEW.md`; `switchboard/api.py` (`SecurityHeadersMiddleware`), `tests/test_core.py`, `README.md`, `CLAUDE.md`.
- **What:**
  - Every response now carries `Content-Security-Policy: frame-ancestors 'none'`, `X-Frame-Options: DENY`, `nosniff` and `no-referrer`.
    It's plain ASGI middleware, so SSE streaming is unaffected (checked live).
  - New test checks the headers on every kind of response, including Host rejections, and that no CORS header is sent (49 tests).
  - SECURITY.md: threat model, eight attacks with their defenses, an endpoint table, known limits, the tests that cover each defense,
    contributor rules, and how to report a vulnerability. OVERVIEW.md: the problem, the idea, why no SDK, data sources, architecture, decisions.
- **Why:** the user asked for the docs. Writing the threat model turned up a missing clickjacking defense: the real page carries the token, so a hidden iframe could have been used to trick clicks and typing.
- **Commit:** uncommitted

### 2026-12-07: Phase 2 step 1, in-browser terminals (resume / fork / new)
- **Files:** new `switchboard/launch.py`, `switchboard/terminal/{__init__,pty_posix,pty_windows,manager}.py`,
  `switchboard/static/vendor/` (xterm.js, addon-fit, licenses), `tests/{test_launch,test_terminal,test_api_terminals}.py`.
  Changed: `api.py`, `store.py` (`find`), `platform.py` (`spawn_pty`, `known_tool_locations`), `static/{index.html,app.js,style.css}`,
  `pyproject.toml` (deps `websockets`, `ptyprocess`/`pywinpty` by OS; pytest warning filter), `CLAUDE.md`.
- **What:**
  - Start a terminal (`POST /api/terminals`) to **resume** a closed session, **fork** an open one, or start a **new** session in a project.
  - The real CLI runs in a PTY and streams to xterm.js over a WebSocket. Terminals survive closing the tab (with scrollback replay) and end when the server stops.
  - Security: a per-run token embedded in the page, an Origin check, and the Host allowlist. Resuming a session open elsewhere returns 409 and the UI offers Fork.
  - UI: Resume, Fork and Show buttons on cards, + Claude and + Codex per project, and a bottom dock with tabs, minimize and close.
  - 29 new tests (48 total), including the security rejections.
- **Why:** Phase 2: work in any session from the dashboard.
- **Commit:** uncommitted

### 2026-12-06: Phase 1, read-only session dashboard + MIT license
- **Files:** `pyproject.toml`, `switchboard/` (`__init__`, `__main__`, `models`, `platform`, `cache`, `store`,
  `watcher`, `api`, `sources/{__init__,claude,codex}`, `static/{index.html,style.css,app.js}`),
  `tests/` (`conftest`, `test_claude`, `test_codex`, `test_core`), `README.md`, `CLAUDE.md`, `LICENSE`
- **Also:** MIT `LICENSE` (referenced from `pyproject.toml` and the README). The README quick start now has separate macOS and Windows sections,
  using the `py -3` launcher on Windows, and explains how to run it again later (`switchboard` command after activating the venv).
- **What:**
  - Claude Code reader: transcripts, `ai-title`, and live status from `sessions/<pid>.json`.
  - Codex reader: read-only `threads` table, rollout turn state and a daemon liveness check.
  - SQLite parse cache, background refresh store, watchdog watcher, and FastAPI on 127.0.0.1 with a Host check and an SSE change stream.
  - Plain HTML/JS dashboard (grouped by project, search, tool and status filters, light/dark).
  - 19 tests on synthetic data. README with quick start for Mac and Windows. CLAUDE.md commands and code map.
- **Why:** Phase 1 of the roadmap: see every session in one place.
- **Commit:** d40f98e

### 2026-12-06: Cross-platform requirement (Windows + macOS)
- **Files:** `CLAUDE.md`, `.gitattributes` (new), `progress.md`, `changes.md`
- **What:** Added a "Cross-platform" section to CLAUDE.md (pathlib, per-OS PTY behind one interface, environment-marker
  dependencies, UTF-8, test notes) and a `.gitattributes` that normalizes line endings to LF, with CRLF for Windows scripts.
- **Why:** The project is developed on macOS and also used on a Windows laptop.
- **Commit:** 56aef85

### 2026-12-06: Initial project scaffolding
- **Files:** `CLAUDE.md`, `progress.md`, `changes.md`, `.gitignore`
- **What:** Added agent instructions, the session progress log, this change log, and Python/macOS ignores (including `Inputs/`).
- **Why:** Set up the working conventions before writing any code.
- **Commit:** d43f6aa

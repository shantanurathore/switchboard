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
- **Commit:** uncommitted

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

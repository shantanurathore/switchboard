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

### 2026-12-16: Resizable terminal dock
- **Files:** `static/{index.html,app.js,style.css}`, `README.md`.
- **What:** a drag handle on the dock's top edge (`#dock-resize`, `role="separator"`) sets `--dock-h`; clamped to 140 px … window
  height − 90 px, saved in `localStorage` (`sb.dockH`), re-clamped on window resize. Double-click resets to the default; ↑/↓ (Shift for
  bigger steps) resize from the keyboard. While dragging, the terminal ignores the pointer, and the PTY refit is debounced (60 ms).
- **Why:** user request: sometimes a bigger terminal is wanted, sometimes more of the page.
- **Commit:** uncommitted

---

### 2026-12-14: Briefing view (the new start page)
- **Files:** new `switchboard/briefing.py`, `tests/test_briefing.py`; `platform.py` (`run_git`: no shell, CREATE_NO_WINDOW on Windows),
  `context.py` (`_entries` → `entries`, shared), `api.py` (`GET /api/briefing`), `static/{index.html,app.js,style.css}`,
  `README.md`, `CLAUDE.md`, `docs/OVERVIEW.md`, `SECURITY.md`.
- **What:** Briefing / Sessions switch; the page opens on Briefing. One card per project: waiting/working chips, "Waiting on you"
  (from progress.md's `Waiting on Shan:` line unless it says Nothing), where we left off (latest session heading + Done), Next,
  the agent's last message, open items (first 3 + count), git line (branch, changed, unpushed, last commit), a note when the session ran
  on after progress.md was last written, and Resume/Fork, Notes, 📁. Sorted: needs you → working → most recent. Filters hidden in
  this view. Refreshes every 15 s while visible plus on every session change. Session card action refactored into `wireSessionAction`.
- **Why:** user's "I'm the manager, the agents report to me" idea: see where every project stopped without asking a chatbot. First
  version without AI (user's choice): instant, free, nothing leaves the machine.
- **Commit:** 70a77cd

---

### 2026-12-14: Open-folder button per project
- **Files:** `platform.py` (`open_folder`: Finder via `open`, Explorer via `os.startfile`, `xdg-open` on Linux; no shell),
  `api.py` (`POST /api/open-folder`, `FolderRequest`), `static/{index.html,app.js}`, `tests/test_context.py`, `SECURITY.md`, `CLAUDE.md`, `README.md`.
- **What:** a 📁 button next to Notes/+Claude/+Codex opens the project's folder in the file manager.
- **Why:** user request: jump to files an agent just created or downloaded. It *does* something on the machine, so it needs the token
  and Origin check and only accepts folders that are some session's working folder.
- **Commit:** 0cc8b64

---

### 2026-12-10: Layer 1D, project notes panel
- **Files:** new `switchboard/context.py`, `tests/test_context.py`; `api.py` (`GET /api/context`, `GET /api/context/file`),
  `static/{index.html,app.js,style.css}`, `pyproject.toml` (+ `markdown-it-py`), `README.md`, `CLAUDE.md`, `docs/OVERVIEW.md`, `SECURITY.md`.
- **What:** a Notes button on each project panel (shown only when the project has notes) opens a right-hand panel with tabs for
  `progress.md`, `CLAUDE.md`, `AGENTS.md`, `README.md`, `changes.md`, rendered on the server. Shows last-updated time and size, a
  refresh button, Esc/✕ to close; cards reflow beside it; GitHub task lists become ☐/☑. Full width under 900 px.
- **Why:** see where a project stands (its own progress log) without opening a chat. Access is limited to known session folders and
  five file names, and rendering treats the files as untrusted (see SECURITY.md, Data handling).
- **Commit:** 0cc8b64

---

### 2026-12-09: Cost per session/project, and session cards in a grid
- **Files:** new `switchboard/pricing.py`, `switchboard/static/costview.js`, `tests/test_pricing.py`, `tests/test_costview.py`;
  `models.py` (`tokens`, `cost_usd`, `cost_partial`, `limits`, `usage_fields`), `sources/claude.py` (claude-v3 + pricing version),
  `sources/codex.py` (codex-v4), `static/{index.html,app.js,style.css}`, `tests/test_codex.py`, `README.md`, `CLAUDE.md`, `docs/OVERVIEW.md`.
- **What:**
  - Claude: tokens from `message.usage`, counted once per `message.id` (a reply is written as several entries; 150 of 190 ids repeated in a
    real log), plus subagent transcripts. Cost = tokens × public API price by model (prefix match for dated ids), with 5m/1h cache-write
    rates, fast mode 2x, and Haiku 5.5's >100K-prompt tier.
  - Codex: each request priced from the *increase* in the running `token_count` total, with the model from `turn_context` and
    OpenAI's official standard-tier prices (long-context >272K: 2x input, 1.5x output). A fork's total starts from its parent's, so the
    baseline is (first total − first last-request usage): no double counting. Newest plan-usage snapshot kept too.
  - UI: header line "$X est. API cost · N tokens · Codex plan: n% of 5h, n% of week"; cost per project head; cost and tokens on each card,
    with a tooltip breakdown. "+" marks totals that leave out unpriced tokens. Cards sit in a grid inside each project panel, and
    panels size to their cards (up to 4 across) and pack side by side, so single-session projects are one square panel. Project heads are
    two lines (name, then count · cost · new buttons); the full path is the heading's tooltip.
- **Why:** user asked for cost first (Codex too), and square panels side by side without full-width project rows. Chose tokens + "est." dollars (user picked it) because neither tool
  records money spent and subscription users don't pay API prices.
- **Commit:** 29390ca

### 2026-12-08: Layer 1B, time shortcuts
- **Files:** new `switchboard/static/timeview.js`, `tests/test_timeview.py`; `static/{index.html,app.js,style.css}`, `sources/__init__.py`
  (`activity_spans`), `sources/claude.py` (claude-v2), `sources/codex.py` (codex-v3), `models.py` (`activity`), tests, `README.md`, `CLAUDE.md`.
- **What:**
  - **When** buttons: Any time / Today / Yesterday / Last 7 days / Gone quiet (no open session and nothing for 14+ days), using local calendar days.
  - A Newest/Oldest sort toggle (remembered in localStorage). The summary line says what's being shown.
  - **Resume all (N):** only in a time view, only closed sessions without a Switchboard terminal, newest first, at most 6, with an inline Open/Cancel confirmation.
    It reports how many opened, failed or were skipped.
  - Parsers now record **activity spans** per session, so a session worked on yesterday *and* today appears under both.
  - Date logic lives in `timeview.js` (pure functions). 5 Node-run tests, including the 23-hour DST day; 1 span test; parser tests extended (64 total).
  - **Fix (user report: Today/Yesterday did nothing):** the browser ran a stale cached `app.js` against the new page. Every response now sends
    `Cache-Control: no-cache` (the page keeps `no-store`), so browsers re-check files cheaply via ETag (304). Regression test added.
  - **Fix (found in a headless screenshot):** `.dock { display: flex }` overrode the `hidden` attribute, so an empty terminal panel covered half the page
    when no terminals were open. A global `[hidden] { display: none !important; }` rule fixes it. Also an empty favicon, to stop a 404 on every load.
- **Why:** user's time-shortcut idea (Layer 1B). Spans fix the "last activity only" blind spot and feed the future daily log (Layer 3).
- **Commit:** 4908c1f

### 2026-12-07: Phase 2 step 2 (1A), Codex terminals and per-session Codex status
- **Files:** `switchboard/platform.py` (`codex_processes`, `CodexProcess`; replaces `codex_client_cwds`), `switchboard/sources/codex.py`
  (`read_client_args`, `_open_sessions`, fork fields, `PARSER_KEY` codex-v2), `switchboard/models.py` (`forked_from`), `switchboard/store.py`,
  `static/{index.html,app.js,style.css}` (fork label), tests (`test_codex.py` +9, `test_core.py` +1), `README.md`, `docs/OVERVIEW.md`, `CLAUDE.md`.
- **What:**
  - Codex "idle" is now **per session** instead of per folder. Each running `codex` process is mapped to the session it has open:
    `resume <id>` gives that id; `codex`, `codex fork` and `codex exec` claim the newest thread created in their folder after they started
    (newest process first). Background services (`app-server`, `exec-server`, …) are ignored.
  - Open Codex sessions carry the terminal's `pid`, so Switchboard terminals get their session id (tab label, Show button).
  - Forks get `forked_from` and a ⑂ label on the card. Closed forks with no messages of their own are hidden.
  - **Fix (found by the user):** a fork terminal reported the *original* session's id, so the original card linked to the fork's terminal
    and the fork's card offered Fork instead of Show. `Terminal.info()` now gives `session_id` only for resume (new and fork are found by pid),
    plus `source_session_id`. The tab label reads "fork of <title>" until the fork's own title appears. Regression test added.
  - Program detection handles both `\` and `/` in paths (Windows npm `node codex.js`), and wrapper/child duplicates are dropped.
- **Why:** the old folder-wide rule marked every Codex session in a folder as idle as soon as any Codex ran there, which blocked Resume on all of them.
  The ChatGPT app's `exec-server` process would also have marked its folder idle.
- **Commit:** 063e1b7

### 2026-12-07: Security doc, overview doc, anti-clickjacking headers
- **Files:** new `SECURITY.md`, `docs/OVERVIEW.md`; `switchboard/api.py` (`SecurityHeadersMiddleware`), `tests/test_core.py`, `README.md`, `CLAUDE.md`.
- **What:**
  - Every response now carries `Content-Security-Policy: frame-ancestors 'none'`, `X-Frame-Options: DENY`, `nosniff` and `no-referrer`.
    It's plain ASGI middleware, so SSE streaming is unaffected (checked live).
  - New test checks the headers on every kind of response, including Host rejections, and that no CORS header is sent (49 tests).
  - SECURITY.md: threat model, eight attacks with their defenses, an endpoint table, known limits, the tests that cover each defense,
    contributor rules, and how to report a vulnerability. OVERVIEW.md: the problem, the idea, why no SDK, data sources, architecture, decisions.
- **Why:** the user asked for the docs. Writing the threat model turned up a missing clickjacking defense: the real page carries the token, so a hidden iframe could have been used to trick clicks and typing.
- **Commit:** 2694852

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
- **Commit:** 2694852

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

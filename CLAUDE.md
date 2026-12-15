# CLAUDE.md: instructions for the coding agent

## Project
**Switchboard**: "lots of sessions, one place, and you plug into the one that needs you."
A local-only web dashboard that discovers every Claude Code and Codex session across all
project folders (active, idle and closed), shows them grouped by project, and lets the user
resume any session in an in-browser terminal. Later it will flag sessions that are waiting on the user.
Full spec: `Inputs/initialidea.md` (local only, git-ignored, not in the public repo, so it
won't be present on a fresh clone). `Inputs/initialidea.rtf` is the original rich-text version.

Build phases:
1. Session discovery: a read-only dashboard built from the local session logs.
2. Open and interact: resume a session in an xterm.js panel, start new sessions.
3. "Waiting on me": Claude Code hooks ping the local server when a session stops or needs approval.

## Session start ritual
1. Read `progress.md` first: the **Open items** section and the latest session.
2. Read `changes.md` only when you need detail about past code changes.
3. These two files are the project's working memory. Trust them, and don't re-explore the
   whole repo or ask for the earlier conversation when they already answer the question.
   Verify against the code only when you're about to change it.

## Logging rules (do these without being asked)
- **progress.md**: after every meaningful step, record what was done, the decisions (each
  with a one-line *why*), discoveries and findings, and open questions or next steps. Put the newest
  session at the top and keep the **Open items** list current.
- **changes.md**: for every code change, add an entry with the date, files, what changed, why,
  and the commit hash once committed. Use the entry format at the top of that file.
- Keep entries short and scannable. Write in your own words, not pasted output.

## Git workflow
- Remote: https://github.com/shantanurathore/switchboard (**public**). Branch: `main`.
- Commit **only when the user asks**. Each commit should match a `changes.md` entry.
- Write clear, conventional commit messages (e.g. `feat: ...`, `fix: ...`, `docs: ...`).
- Never commit secrets, `.env` files, local settings, personal data, or anything about the
  user's employer. Keep `Inputs/` out of git.

## Plan before big changes
For anything non-trivial (new modules, architecture changes, new dependencies, changes to many files), propose a
short plan and wait for approval before editing. Small, obvious fixes can go ahead directly.

## Constraints
- Runs on **localhost only**. No cloud services and no outside network calls.
- **Read-only** access to `~/.claude` and `~/.codex`. Never modify the tools' own session files.
- Nothing specific to an employer. The app reads only the standard Claude and Codex folders.
- Related tools (Claude Squad, Nimbalyst/Crystal, ccmanager, agent-deck): take ideas
  only and copy **no code** (Claude Squad is AGPL-3.0).
- This is a portfolio project: clean code, a good README and screenshots.

## Tech stack
- Backend: Python + FastAPI (local server)
- File watching: `watchdog` on the Claude and Codex log folders
- Cache: SQLite
- Frontend: simple React or plain HTML (not decided yet)
- Browser terminal: xterm.js
- PTY: `pywinpty` on Windows and `ptyprocess` (or stdlib `pty`) on macOS, both behind one
  small interface (see Cross-platform below). The final choice is tracked in progress.md.

## Cross-platform (Windows + macOS): required
The app must run on **both** a Windows laptop and a MacBook. Development happens on macOS,
and the code is pulled onto Windows through GitHub.
- Use `pathlib.Path` and `Path.home()` for every path. Never hard-code `/` or `\`, `~`, or user names.
- Locate the Claude and Codex data folders per OS, and check them on both systems.
- Keep OS-specific code (PTY spawning, shell choice such as `zsh`/`bash` vs PowerShell/`cmd`, and how the
  `claude`/`codex` executables are found, e.g. `.cmd` shims on Windows) behind one module with a
  shared interface. Don't scatter `sys.platform` checks around the code.
- Platform-only dependencies use environment markers, e.g.
  `pywinpty; sys_platform == "win32"` and `ptyprocess; sys_platform != "win32"`.
- Any helper scripts have both a macOS/Linux version and a Windows version, or are written in Python (preferred).
- Open text files with an explicit `encoding="utf-8"`. Line endings are normalized by `.gitattributes`.
- When a feature has OS-specific behavior, note in progress.md whether it has been tested on
  macOS, Windows, or both.

### Commands
Use the project venv: `.venv/bin/...` on macOS, `.venv\Scripts\...` on Windows.
- Install: `python -m venv .venv` then `pip install -e ".[dev]"`
- Run: `python -m switchboard` (port 8765, opens the browser). Add `--no-browser` and `--port N` as needed.
  When testing, set `SWITCHBOARD_DATA_DIR` to a scratch folder so the real cache isn't touched.
- Test: `pytest`
- Lint/format: `ruff check . && ruff format --check .`

### Code map
- `switchboard/platform.py`: **all** OS-specific code (data folders, app-data folder, pid and process checks, `open_folder`, `run_git`, `codex_processes()` listing; what Codex arguments *mean* is decided in `sources/codex.py`)
- `switchboard/sources/claude.py`, `sources/codex.py`: read each tool's files and produce `models.Session` records.
  The format notes are in each module's docstring.
- Sessions carry `activity`: [start, end] spans of work (a gap of 30+ min starts a new span; `sources.activity_spans`), so the dashboard can tell
  which days a session was worked on, not only when it was last touched.
- `switchboard/pricing.py`: Claude and OpenAI API price tables and the cost estimate. **Bump `PRICING_VERSION`** when prices change (it's part of Claude's
  `PARSER_KEY`, so cached transcripts are re-costed). Sessions carry `tokens`, `cost_usd` (None = no known price) and `cost_partial`;
  Codex sessions also carry `limits` (plan usage snapshot).
- `switchboard/context.py`: the project notes panel. A fixed file list (`CONTEXT_FILES`), case-insensitive names, no symlinks out of the
  project, 512 KB cap, rendered with markdown-it-py (raw HTML off, safe links only, images as text). The API only serves folders that are
  some session's `project_path` (`/api/context`, `/api/context/file`).
- `switchboard/briefing.py`: the Briefing view (`GET /api/briefing`). Parses the newest `## ` section of `progress.md` (labels: Done, Next,
  Decisions, Learned, Waiting on Shan; three formatting styles) and unchecked open items; git via `platform.run_git` with
  `--no-optional-locks` so it never writes the repo's index. Session-derived parts (waiting/working, last message) are computed in `app.js`.
- `switchboard/cache.py`: SQLite cache of parsed transcripts, keyed by path, size, mtime and parser version.
  **Bump `PARSER_KEY`** in a source module whenever its parser output changes.
- `switchboard/store.py`: background refresh, triggered by file events and a 5-second poll. `version` goes up only on real changes.
- `switchboard/watcher.py`: watchdog setup.
- `switchboard/api.py`: FastAPI with `/api/sessions`, `/api/events` (SSE), `/api/tools`, `/api/terminals` (+ WebSocket) and the UI.
  **Security model is in its docstring.** Any endpoint that starts, stops or writes anything must use `require_auth` (token plus Origin),
  and WebSockets check both by hand. `SecurityHeadersMiddleware` adds anti-framing headers. Don't weaken this (see `SECURITY.md`).
- `switchboard/launch.py`: the *only* place commands are built. Only `claude` and `codex` are allowed, with no shell, and session ids validated as UUIDs.
- `switchboard/terminal/`: the `Pty` interface, `pty_posix.py` (ptyprocess) and `pty_windows.py` (pywinpty), chosen via `platform.spawn_pty`.
  `manager.py` holds the running terminals, the reader threads and the scrollback.
- `switchboard/static/`: plain HTML, CSS and JS with no build step. `timeview.js` holds the pure date logic for the time shortcuts
  (local-midnight windows, activity spans, gone quiet, Resume all plan), tested from `tests/test_timeview.py` through Node (skipped without Node). `costview.js` likewise holds the cost/token formatting and
  totals (`tests/test_costview.py`). `static/vendor/` has xterm.js 5.5.0 and addon-fit 0.10.0, copied
  from npm after checking their integrity (MIT, licenses included). Don't load anything from a CDN.
- `tests/`: synthetic fixtures only (`conftest.py` builders). Never commit real transcripts.

## Other docs
More structure docs (e.g. `ARCHITECTURE.md`) may be added later. List each one here
with a one-line description when it's created.
- `progress.md`: session log, decisions, discoveries, open items
- `SECURITY.md`: threat model, each attack and its defense, the security tests, and the rules for contributors. Update it with any security change.
- `docs/OVERVIEW.md`: the idea, why there's no SDK (reads the tools' files, runs the real CLIs), the architecture and the design decisions.
- `changes.md`: code change log linked to commits

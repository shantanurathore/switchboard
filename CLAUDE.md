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
- `switchboard/platform.py`: **all** OS-specific code (data folders, app-data folder, pid and process checks)
- `switchboard/sources/claude.py`, `sources/codex.py`: read each tool's files and produce `models.Session` records.
  The format notes are in each module's docstring.
- `switchboard/cache.py`: SQLite cache of parsed transcripts, keyed by path, size, mtime and parser version.
  **Bump `PARSER_KEY`** in a source module whenever its parser output changes.
- `switchboard/store.py`: background refresh, triggered by file events and a 5-second poll. `version` goes up only on real changes.
- `switchboard/watcher.py`: watchdog setup. `api.py`: FastAPI with `/api/sessions`, `/api/events` (SSE) and the static UI.
- `switchboard/static/`: plain HTML, CSS and JS with no build step.
- `tests/`: synthetic fixtures only (`conftest.py` builders). Never commit real transcripts.

## Other docs
More structure docs (e.g. `ARCHITECTURE.md`) may be added later. List each one here
with a one-line description when it's created.
- `progress.md`: session log, decisions, discoveries, open items
- `changes.md`: code change log linked to commits

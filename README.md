# switchboard
lots of sessions, one place, and you plug into the one that needs you.

Switchboard is a local web dashboard that finds every **Claude Code** and **Codex** session on your
machine, across all your project folders, and shows them in one place: which are working, which are
waiting on you, and which are closed.

**Read more:** [the idea and how it works](docs/OVERVIEW.md) · [security model](SECURITY.md)

> **Status:** Phase 2 in progress. Sessions can now be resumed, forked or started in an in-browser
> terminal. See the [roadmap](#roadmap).

## Features
**Work in any session (Phase 2)**
- **Resume** a closed session, **Fork** one that's open elsewhere (the original stays untouched), or start a
  **new** Claude Code / Codex session in any project, all in a real terminal in the page (xterm.js)
- Several terminals in tabs; minimize the dock, or drag its top edge to make it taller or shorter (remembered)
- Closing the browser tab doesn't kill anything: reopen the page and you're reattached, with recent output

**See every session (Phase 1)**
- Lists Claude Code and Codex sessions as cards in compact project panels that sit side by side
- **Cost at a glance:** token counts and an estimated API-equivalent cost per session, per project and in total
  (Claude and Codex models; Claude subagents included), plus your Codex plan usage (% of the 5-hour and weekly limits). On a
  subscription you don't pay the estimate; it shows what the same work would cost on the API.
- **Briefing (the start page):** one card per project, like a status report from your agents: what's waiting on you,
  where the work left off and the next step (read from the project's `progress.md`), open items, the agent's last message,
  and git state (uncommitted / unpushed changes). Projects that need you come first. No AI involved: it reads what's there.
- **📁 Open folder:** one click shows the project's folder in Finder / Explorer
- **Project notes:** a Notes button opens a side panel with the project's `progress.md`, `CLAUDE.md`, `AGENTS.md`,
  `README.md` and `changes.md`, rendered, so you can see where a project stands without opening a chat
- Live status for each session: **active** (working), **idle** (open, waiting on you), **closed**
- Title, last message, git branch and last activity time for each session
- Updates live as sessions change (file watching plus server-sent events)
- Search, plus filters by tool and status
- Time shortcuts: **Today**, **Yesterday**, **Last 7 days**, and **Gone quiet** (projects untouched for 14+ days), plus a
  Newest/Oldest sort. From any of them, **Resume all** opens up to 6 closed sessions at once, after asking first.
- Works on **macOS and Windows**

## Privacy and safety
- Runs on `127.0.0.1` only and makes **no outside network calls**.
- Only **reads** the standard `~/.claude` and `~/.codex` folders and never modifies them.
- Rejects requests addressed to any other hostname, which protects against DNS rebinding.
- Anything that starts or controls a terminal needs a secret token, created fresh each time the server starts, and must come
  from the dashboard page itself (Origin check). Only `claude` and `codex` can ever be launched, and never through a shell.
- The dashboard refuses to be shown inside another site's iframe (anti-clickjacking headers).
- Full threat model, the attack each layer blocks, and the tests that prove it: **[SECURITY.md](SECURITY.md)**.
- Its own cache lives in your user app-data folder (macOS: `~/Library/Application Support/Switchboard`,
  Windows: `%LOCALAPPDATA%\Switchboard`).

## Quick start
Requires Python 3.11+.

**macOS / Linux**
```bash
git clone https://github.com/shantanurathore/switchboard.git
cd switchboard
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
switchboard                    # or: python -m switchboard
```

**Windows (PowerShell)**, using the `py` launcher that comes with Python for Windows:
```powershell
git clone https://github.com/shantanurathore/switchboard.git
cd switchboard
py -3 -m venv .venv
.venv\Scripts\Activate.ps1     # if blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
pip install -e .
switchboard                    # or: python -m switchboard
```

Both open http://127.0.0.1:8765 in your browser. Press Ctrl+C to stop.
Next time, just `cd` into the folder, activate the venv, and run `switchboard`. Without activating:
`.venv/bin/switchboard` (macOS) or `.venv\Scripts\switchboard` (Windows).

Options: `--port 9000`, `--no-browser`.
Environment overrides: `CLAUDE_CONFIG_DIR`, `CODEX_HOME`, `SWITCHBOARD_DATA_DIR`, and
`SWITCHBOARD_CLAUDE_BIN` / `SWITCHBOARD_CODEX_BIN` if a CLI isn't found automatically (Switchboard also checks
common install locations, including the Codex bundled with the ChatGPT desktop app on macOS).

## How it works
| Tool | Session list | Live status |
|---|---|---|
| Claude Code | `~/.claude/projects/<folder>/<session>.jsonl` transcripts | `~/.claude/sessions/<pid>.json` exists while a session runs and reports busy or idle |
| Codex | `threads` table in `~/.codex/state_N.sqlite`, opened read-only, plus rollout transcripts | an unfinished turn while Codex's background daemon is alive means active; a running `codex` process that has the session open (`codex resume <id>`, or the session it created) means idle |

These are internal formats of each tool and may change between versions. The parsers skip anything
they don't recognize and are covered by tests that use made-up sample data.

## Development
```bash
pip install -e ".[dev]"
pytest                         # tests for the browser time logic run if Node.js is installed
ruff check . && ruff format --check .
```

## Roadmap
1. ✅ **Session discovery**: a read-only dashboard
2. 🚧 **Open and interact**: resume any session in an in-browser terminal (xterm.js) and start new sessions
3. **Waiting on me**: Claude Code hooks flag sessions that need your input or approval

## License
[MIT](LICENSE)

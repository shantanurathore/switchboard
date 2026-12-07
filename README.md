# switchboard
lots of sessions, one place, and you plug into the one that needs you.

Switchboard is a local web dashboard that finds every **Claude Code** and **Codex** session on your
machine, across all your project folders, and shows them in one place: which are working, which are
waiting on you, and which are closed.

> **Status:** Phase 1 (read-only session discovery). Resuming sessions in an in-browser terminal
> and "waiting on me" alerts are next. See the [roadmap](#roadmap).

## Features (Phase 1)
- Lists Claude Code and Codex sessions grouped by project folder
- Live status for each session: **active** (working), **idle** (open, waiting on you), **closed**
- Title, last message, git branch and last activity time for each session
- Updates live as sessions change (file watching plus server-sent events)
- Search, plus filters by tool and status
- Works on **macOS and Windows**

## Privacy and safety
- Runs on `127.0.0.1` only and makes **no outside network calls**.
- Only **reads** the standard `~/.claude` and `~/.codex` folders and never modifies them.
- Rejects requests addressed to any other hostname, which protects against DNS rebinding.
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
Environment overrides: `CLAUDE_CONFIG_DIR`, `CODEX_HOME`, `SWITCHBOARD_DATA_DIR`.

## How it works
| Tool | Session list | Live status |
|---|---|---|
| Claude Code | `~/.claude/projects/<folder>/<session>.jsonl` transcripts | `~/.claude/sessions/<pid>.json` exists while a session runs and reports busy or idle |
| Codex | `threads` table in `~/.codex/state_N.sqlite`, opened read-only, plus rollout transcripts | an unfinished turn while Codex's background daemon is alive means active; a Codex process in the project folder means idle |

These are internal formats of each tool and may change between versions. The parsers skip anything
they don't recognize and are covered by tests that use made-up sample data.

## Development
```bash
pip install -e ".[dev]"
pytest
ruff check . && ruff format --check .
```

## Roadmap
1. ✅ **Session discovery**: a read-only dashboard
2. **Open and interact**: resume any session in an in-browser terminal (xterm.js) and start new sessions
3. **Waiting on me**: Claude Code hooks flag sessions that need your input or approval

## License
[MIT](LICENSE)

# Switchboard: the idea, the approach, and how it works

> *Lots of sessions, one place, and you plug into the one that needs you.*

## The problem
AI coding agents changed how a working day looks. Instead of one editor and one project, it's now
normal to have **five or ten projects going at once**, each in its own folder with its own
Claude Code or Codex session, each in its own terminal tab:

- *Which tab was the API refactor in?*
- *Did the Codex run on the data pipeline finish, or is it waiting for me to approve something?*
- *I closed that session yesterday. What was it called, and how do I get back into it?*

Answering those means hunting through terminal windows and folders, and switching context costs
more than the hunting. Both tools save every session to disk and can resume any of them, but
nothing shows them **all together**.

## The idea
One local web page that:
1. **Finds every session**: Claude Code and Codex, every project folder, whether active, idle or closed.
2. **Shows them grouped by project**, with a title, the last message, the git branch and when it last did something.
3. **Lets you jump in**: resume any session in a real terminal right inside the page, fork it,
   or start a new one, and switch between them like browser tabs.
4. *(Next)* **Tells you which sessions are waiting on you**, so you only switch when it's worth it.

That's the switchboard metaphor: lots of lines, one operator, and you plug into the line that's ringing.

### Where it fits
Tools like Claude Squad, Nimbalyst (formerly Crystal), ccmanager and agent-deck focus on *launching* many
parallel agents, often in git worktrees. Switchboard focuses on the sessions **you already have**:
discovering existing and past sessions across all your projects, and giving you one simple
dashboard to move between them. It needs no tmux, no new workflow, and doesn't change how you
start sessions. (Those projects inspired ideas only; no code is shared.)

---

## How it works: no SDKs, just the tools' own files and CLIs
A natural assumption is that this uses the **Claude Agent SDK** or the **Codex SDK**. It deliberately
doesn't. The SDKs are for *building* agents: your code calls the model and creates new sessions
through code. Switchboard's job is different. It needs to find the sessions *you* started in your terminal
and put you back into *those exact conversations*, with the interactive interface you already
know. So it works with what both tools already do locally:

| Need | How Switchboard does it |
|---|---|
| List sessions | Reads the transcripts each tool already writes to disk (read-only) |
| Know what's running | Reads each tool's live-process markers and checks those process ids |
| Resume / fork / new | Runs the **real CLI** (`claude --resume <id>`, `codex resume <id>`, ...) in a pseudo-terminal |
| Show it in the browser | Streams that terminal to **xterm.js**, the terminal component VS Code uses |

Benefits of this approach:
- **No API keys, no extra cost, no new login.** The CLIs use the sign-in you already have.
- **Full fidelity.** You get the real Claude Code / Codex interface: slash commands, permission prompts,
  settings, MCP servers. Nothing is reimplemented.
- **Nothing to migrate.** Sessions started in Switchboard are normal sessions, so you can resume them in a plain
  terminal later, and the other way round.
- **Fully local.** Switchboard makes no network calls; only the CLIs talk to their own services, as they always do.

The trade-off: the files on disk are each tool's **internal formats**, which can change between versions. The
parsers are written defensively (they ignore unknown entries and skip half-written lines), and
tested against synthetic samples.

### Where the data comes from
**Claude Code**
- `~/.claude/projects/<encoded-folder>/<session-id>.jsonl`: one JSON object per line. User and assistant
  messages carry `cwd` (the project folder) and `gitBranch`. An `ai-title` entry holds the session title.
- Assistant entries carry `message.usage` (token counts) and `message.model`. One API response is written as several
  entries with the same `message.id`, so tokens are counted once per id. Subagent transcripts
  (`<session-id>/subagents/*.jsonl`) add to their session's total.
- `~/.claude/sessions/<pid>.json`: exists only while a session is running, and has a `status` field
  (`busy` → **active**, anything else → **idle**). No file, or a dead pid → **closed**.

**Codex**
- `~/.codex/state_<N>.sqlite`: a `threads` table indexing every session (folder, title, transcript path).
  It's opened with a read-only URI because Codex itself writes to it.
- `~/.codex/sessions/YYYY/MM/DD/rollout-*-<id>.jsonl`: the transcript. `task_started` / `task_complete`
  events show whether a turn is in progress, and `task_complete` carries the last reply.
- Codex keeps a background daemon that owns running sessions, even after you press Ctrl+C in the
  terminal. Terminals are just clients of that daemon. So **active** = a turn is open and the daemon is alive;
  **idle** = a running `codex` process has that session open. That's read from its command line (`codex resume <id>`),
  or, for a new session or fork, it's the session Codex created in that folder after the process started. Anything else is **closed**.
- `token_count` events in the rollout carry running token totals and the plan's usage limits (% used of the 5-hour
  and weekly windows, with reset times). A fork's running total continues from its parent's, so each session counts
  only the increase; each request is priced with the model named in the turn's `turn_context`.
- Forks record their origin (`forked_from_id`), so the dashboard labels them. Codex writes a fork straight away, even before
  you type, so forks with no messages of their own are hidden.

---

## Architecture

```
            ~/.claude  ~/.codex          (read-only)
                 │        │
     watchdog ───┤        ├─── 5 s poll (catches processes exiting)
                 ▼        ▼
         sources/claude.py  sources/codex.py   parse → Session records
                 │        │
                 └──► cache.py (SQLite: re-parse only changed files)
                          │
                      store.py  ── version number bumps only on real change
                          │
   ┌──────────────────────┴───────────────────────────────┐
   │ api.py (FastAPI, 127.0.0.1 only)                      │
   │  GET  /api/sessions     session list                  │
   │  GET  /api/events       Server-Sent Events: "changed" │
   │  POST /api/terminals    resume | fork | new ──► launch.py (allowlisted commands)
   │  WS   /api/terminals/{id}/ws   ◄──► terminal/manager.py ◄──► PTY ◄──► claude / codex
   └──────────────────────────────────────────────────────┘
                          │
              static/ (plain HTML + JS + xterm.js)
```

### Backend (Python, FastAPI)
| Module | Role |
|---|---|
| `sources/claude.py`, `sources/codex.py` | Turn each tool's files into one shared `Session` model (`models.py`). Format notes live in each module's docstring. |
| `pricing.py` | Public API prices per Claude and OpenAI model, and the cost estimate (cache writes by TTL, fast mode, long-prompt tiers). No tool writes a dollar figure, so cost is tokens × price, shown as "est.". Models without a known price show tokens only. |
| `context.py` | Project notes for the side panel: finds a fixed list of files (`progress.md`, `CLAUDE.md`, `AGENTS.md`, `README.md`, `changes.md`) in a known project folder and renders them with `markdown-it-py`, raw HTML off, only http(s)/mailto links, images shown as text (no outside requests). |
| `briefing.py` | The Briefing start page: parses the latest session of a project's `progress.md` (Done / Next / Decisions / "Waiting on Shan", in the label styles projects use) and its unchecked open items, plus read-only git state (`git --no-optional-locks status`, last commit). Cached by file mtime and a 15-second git TTL. No AI. |
| `cache.py` | SQLite cache of parsed transcripts, keyed by path + size + modified time + parser version, so reloads are instant (~60 ms for a full refresh). |
| `store.py` | Holds the current session list in memory and refreshes it in the background. A version number tells the browser when something actually changed. |
| `watcher.py` | `watchdog` file events on the tools' folders trigger a refresh (debounced 0.3 s). |
| `launch.py` | The **only** place commands are built: `claude`/`codex`, three modes, no shell. |
| `terminal/` | A small `Pty` interface with two implementations: `ptyprocess` on macOS/Linux, `pywinpty` (ConPTY) on Windows. `manager.py` runs a reader thread per terminal, keeps 512 KB of scrollback, and fans output out to connected browsers. |
| `platform.py` | **All** operating-system differences in one place: data folders, process checks, PTY choice, where the CLIs are installed. |
| `api.py` | HTTP + SSE + WebSocket, and the security model (see [SECURITY.md](../SECURITY.md)). |

### Frontend (no build step)
Plain HTML, CSS and JavaScript. Session cards (each showing its cost) in project panels that size to their cards and sit side by side, with search and tool and status filters,
a Briefing start page (one status card per project, those waiting on you first), a side panel with each project's notes (rendered on the server), and a terminal dock at the bottom with tabs. It listens to the SSE stream and reloads the list only when the
version changes. xterm.js and its fit addon are shipped in `static/vendor/` rather than loaded from a CDN.

### Key design decisions
| Decision | Why |
|---|---|
| Read the tools' own files instead of an SDK | You get back into *your* sessions, with the real interface and no API keys. |
| Real CLI in a PTY, streamed to xterm.js | Full fidelity; works the same for both tools. |
| Watch files **and** poll every 5 s | A process exiting doesn't touch any file, but status must still change to closed. |
| SQLite parse cache | Big transcripts are parsed once; only changed files are read again. |
| Resuming an open session is blocked → Fork | Two processes writing to one session would corrupt its history. |
| Terminals survive closing the browser tab | Closing a tab shouldn't kill a running agent; reopen the page and you're reattached with recent output. |
| Plain HTML/JS, no framework | Nothing to build, easy to read, and fast. |
| Python | Fast to write, good libraries for file watching and PTYs on both operating systems. |
| One `platform.py` for OS differences | The same code runs on macOS and Windows, with no `if windows` checks scattered around. |

---

## Security in one paragraph
Because the server can start programs that run commands, it treats every request as suspicious:
it listens on `127.0.0.1` only, rejects foreign `Host` names (DNS rebinding), refuses to be shown in
another site's iframe (clickjacking), requires a secret per-run token embedded in the page, plus a
matching `Origin`, for anything that starts or controls a terminal (cross-site requests and WebSocket
hijacking), and can only ever launch `claude` or `codex` with fixed arguments and no shell. The full
threat model is in **[SECURITY.md](../SECURITY.md)**.

---

## How it was built
Switchboard was built in a pair-programming style with Claude Code as the coding agent. A few
practices kept that collaboration on track, and they're visible in the repo:
- **`CLAUDE.md`**: standing instructions for the agent: constraints, cross-platform rules, the code map, and
  the security rules that must not be weakened.
- **`progress.md`**: a running log of decisions (each with a *why*), discoveries and open items. It's the
  project's memory between sessions.
- **`changes.md`**: every code change, linked to its commit.
- **Verify against reality.** Both tools' file formats were explored on a real machine before any parser was written
  (looking at structure and field names only, never conversation content). Every
  feature was then checked end to end against the real CLIs, which caught bugs the unit tests couldn't. For example,
  the production server was missing the WebSocket library, which the test client doesn't need.

## Roadmap
1. ✅ **Session discovery**: a read-only dashboard across all projects.
2. 🚧 **Open and interact**: resume, fork and start sessions in in-browser terminals. *(Claude done; Codex
   and dock polish next; Windows testing.)*
3. **Waiting on me**: Claude Code hooks notify Switchboard when a session finishes or needs approval, so the
   dashboard can flag it, instead of guessing from logs.

Later ideas: a read-only chat history viewer, desktop notifications, and approving tool calls from the dashboard.

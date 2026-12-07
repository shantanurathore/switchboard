# Progress log

Working memory for this project. Read it at the start of every session.
Newest session at the top. Each session lists what was **done**, the **decisions** (with why),
the **discoveries**, and the **next steps**.

## Open items / next steps
- [x] Phase 1 committed and pushed, with the MIT license (hash in changes.md).
- [ ] **Test on the Windows laptop:** run the quick start from the README, confirm the `%USERPROFILE%\.claude` / `.codex` paths, the
      `sessions/<pid>.json` behavior, and Codex client-process detection (`platform.codex_client_cwds`).
- [ ] Verify Codex *idle* detection with a Codex terminal session left open (expected: a client process whose working folder is the project). Also check
      the ChatGPT desktop app and VS Code Codex sessions.
- [ ] Add screenshots to the README. (License done: MIT, chosen by the user on 2026-12-06.)
- [ ] Phase 2 planning: in-browser terminal (xterm.js plus a per-OS PTY layer, `pywinpty` on Windows and `ptyprocess` on macOS, behind one
      interface), resume commands `claude --resume <id>` / `codex resume <id>`.
- [ ] Find out which values Claude's `sessions/<pid>.json` `status` field takes besides `busy`. The code currently treats anything else as idle;
      a "waiting for approval" value would be useful for Phase 3.
- [ ] Decide whether a cleaned-up version of the spec (without employer details) should go in the repo as `docs/SPEC.md`, so it's available on the Windows clone.
- [ ] Discuss whether to add more structure docs (e.g. `ARCHITECTURE.md`).
- [x] Frontend decided: plain HTML + JS.
- [x] Push the scaffolding commits to GitHub: pushed over SSH (`03e7628..56aef85`), and `main` tracks `origin/main`.
- [x] Phase 1: session log paths and formats on macOS (see Session 2). Real Codex session inspected.

---

## Session 2 (2026-12-06): Phase 1 research and build

**Done**
- Explored `~/.claude` and `~/.codex` read-only, looking only at structure and field names, not conversation content.
- **Built Phase 1**: a read-only dashboard (`python -m switchboard`). 19 tests pass and ruff is clean.
  Checked against real data on macOS: 3 sessions listed (this Claude session shown *active*, the Codex session *closed*, an older
  Claude session *closed*). A refresh takes about 60 ms with the cache warm. Page, CSS, JS and API return 200, a foreign `Host` header gets 400,
  and the SSE stream fires and the version bumps on live transcript changes.
- **Tested on:** macOS only. Windows not yet.

**Decisions (build)**
- Status vocabulary: `active` = working on a turn, `idle` = open and waiting on the user, `closed` = no live process. *Why:* matches the spec's
  active/idle/closed and maps directly onto Claude's `status` field (`busy` → active).
- The parse cache is keyed by (path, size, mtime, parser version) in SQLite under the per-user app-data folder. *Why:* instant reloads, and
  only changed transcripts get re-read.
- Refresh is triggered by watchdog events (debounced 0.3 s) **plus** a 5-second poll. *Why:* a process exiting doesn't touch any file.
- Server bound to 127.0.0.1 with a Host-header allowlist. *Why:* stops other websites from reading session content through DNS rebinding.
- Empty closed Claude sessions (no readable messages) are hidden, and so are subagent and archived Codex threads.

**Discoveries: Claude Code (v2.1.x)**
- **Transcripts:** `~/.claude/projects/<encoded-cwd>/<sessionId>.jsonl`, one JSON object per line.
  - The folder name encodes the project path with `/` and spaces turned into `-`, so it **can't be reliably decoded back**.
    Use the `cwd` field inside the entries instead.
  - Entries have a `type` field. The useful ones: `user`/`assistant` (with `message`, `timestamp`, `cwd`, `gitBranch`, `version`,
    `isSidechain`), `ai-title` (`aiTitle`, the session title), `last-prompt` (`lastPrompt`), and `agent-name`. There are many other
    internal types, so the parser must **ignore unknown types**.
  - `<sessionId>/subagents/` holds subagent transcripts. Exclude them from the session list.
- **Running sessions:** `~/.claude/sessions/<pid>.json` holds `pid`, `sessionId`, `cwd`, `startedAt`, `status` (seen: `busy`),
  `updatedAt`, `statusUpdatedAt`, `kind` (`interactive`), `entrypoint` (`cli`) and `name`. The file exists only while the
  process runs. This makes active/idle/closed detection direct, with no guessing from timestamps. Don't read the `.key` files beside it.
- `~/.claude/history.jsonl` is a global prompt history (`display`, `timestamp`, `project`, `sessionId`), useful for quickly showing the latest prompt.

**Discoveries: Codex (CLI 0.174.0, confirmed with a real session)**
- **Index:** `~/.codex/state_5.sqlite` → `threads` table, one row per session. Useful columns: `id`, `rollout_path`, `cwd`,
  `name` (short title, e.g. "Define project setup skill"), `preview` / `first_user_message`, `created_at_ms`, `updated_at_ms`,
  `recency_at_ms`, `source` (`vscode`), `originator` (`codex-tui`), `archived`, `git_branch`, `model`, `cli_version`,
  `thread_source` (`user` vs. sub-agent; filter on it), and `attached_thread_parent_id`. This is the primary source for the list.
- The database is in WAL mode, so the latest data sits in the `-wal` file. Open it read-only (`file:...?mode=ro`, URI) and never write.
  Note: the database file's own modified time doesn't change, so watch the `-wal` file or the `sessions/` folder for changes.
- **Transcript:** `~/.codex/sessions/YYYY/MM/DD/rollout-<timestamp>-<threadId>.jsonl`. Each entry is `{type, timestamp, ordinal, payload}`.
  Types: `session_meta` (payload: `id`, `cwd`, `source`, `originator`, `cli_version`), `turn_context`, `response_item`
  (payload.type: `message` with role/content, `function_call`, `custom_tool_call`, `reasoning`, …), and `event_msg`
  (payload.type: `task_started`, `task_complete` with **`last_agent_message`**, `token_count`, `item_completed`, …), plus others.
  Ignore unknown types.
- `~/.codex/session_index.jsonl` is a lightweight index: `{id, thread_name, updated_at}`.
- **Running session:** `~/.codex/thread-writer-locks/<threadId>.lock` is **held open by the live `codex` process** (confirmed with
  `lsof`). The file itself may stay behind after the session closes, so its existence alone doesn't mean active. Also present:
  `tui-thread-reference-capabilities/<threadId>` (empty marker file).
  - **Correction after closing the session:** the lock is held by Codex's **background app-server daemon**
    (`~/.codex/packages/app-server-daemon/.../codex app-server --managed-daemon`, parent `launchd`, pid in
    `~/.codex/app-server-daemon/daemon.pid`), **not** by the terminal UI. It's still held after the user quits, so it
    **can't be used as an "active" signal.** After closing, nothing else changed: the lock file, the marker file and the `threads` row all stay the same, and
    no "session ended" entry gets written (the transcript just ends on `task_complete`).
  - **Codex status plan:** *active* = a running Codex client process (not the daemon) whose working folder matches the thread's `cwd`
    (via `psutil`, which works on both OSes). Busy or waiting comes from the last turn event (below). Otherwise *closed*, using `recency_at_ms` as the last activity.
    **To verify** the next time a Codex terminal session is open: check that the terminal UI process shows up with the right working folder. The desktop app and
    VS Code sessions may need a different signal. Phase 3 hooks may replace this anyway.
  - **Ctrl+C in the Codex terminal UI only detaches.** Codex prints: "Disconnected from this task. Any running work continues.
    To reconnect, run: `codex resume <threadId>`. Stop the current turn: run `codex agents`, select this task, and press x."
    So a Codex turn can **keep running in the daemon with no terminal attached**. **Revised Codex status rule** (as implemented):
    *active* = a turn is in progress (`task_started` with no `task_complete` after it) **and** the daemon pid is alive; *idle* = no turn
    in progress, but a Codex client process is running in the session's folder; *closed* = otherwise.
  - Phase 2: resume a Codex session with `codex resume <threadId>`. `codex agents` lists running tasks, which might be a cleaner status source later.
- Turn state: the last `event_msg` being `task_started` with no `task_complete` after it means busy. Ending on `task_complete` means
  idle or waiting on the user.
- On this Mac, Codex ships **inside the ChatGPT desktop app** (`/Applications/ChatGPT.app/.../codex-cli/.../codex`), and the app
  runs a background daemon (`~/.codex/app-server-daemon/`). Sessions can come from the CLI, the desktop app or VS Code (`source` /
  `originator` say which). This matters for resuming in Phase 2.

**Decisions**
- Frontend: **plain HTML + JS**, with no Node build step. *Why:* it runs identically on Mac and Windows, and xterm.js can be loaded from a script tag in Phase 2.
- Codex: the user will run a real Codex session first, and the reader will be written from those real files rather than from docs. *Why:* so it's built against what's actually on disk.
- Phase 1 layout as proposed: `switchboard/` package (`platform.py`, `sources/claude.py`, `sources/codex.py`, `cache.py`,
  `watcher.py`, `api.py`, `static/`), with tests using made-up sample data (no real transcripts in the public repo). Start it with `python -m switchboard`, bound to 127.0.0.1.

**Risks / design notes**
- Both formats are internal and undocumented, so they can change with any CLI update. Keep the parsers isolated, tolerant of
  missing fields, and covered by fixture tests.
- Checking whether a pid is alive has to work on Windows too (e.g. `psutil`).
- Windows paths are presumably `%USERPROFILE%\.claude` and `%USERPROFILE%\.codex`, with the overrides `CLAUDE_CONFIG_DIR` / `CODEX_HOME`. Not verified yet.

---

## Session 1 (2026-12-06)

**Done**
- Created `CLAUDE.md`, `progress.md`, `changes.md` and `.gitignore`.
- Initialized git and connected it to https://github.com/shantanurathore/switchboard (public). The repo already
  had a starter commit with `README.md` ("lots of sessions, one place…").

**Decisions**
- Project name is **Switchboard**, replacing the working name "Agent Session Hub". *Why:* it matches the GitHub repo.
- The repo is public. *Why:* this is a portfolio project.
- The user created the repo on github.com and the agent added it as the remote. *Why:* the GitHub CLI (`gh`) isn't installed.
- `progress.md` and `changes.md` serve as the agent's memory across sessions. *Why:* so a new session can pick up the
  work without reloading the whole context.
- `Inputs/` is git-ignored. *Why:* the spec mentions employer and employment-agreement details that don't belong in a public repo.
- Commit only on request, and each commit matches a `changes.md` entry.
- **The app must run on both Windows and macOS.** Development happens on the MacBook, and the code is pulled onto a Windows laptop through GitHub.
  *Why:* the user works on both machines. The rules for this are in CLAUDE.md under "Cross-platform", and `.gitattributes` normalizes line endings.
- The git remote now uses SSH (`git@github.com:shantanurathore/switchboard.git`). *Why:* HTTPS push failed because no
  credentials were stored, and the user's other project (synthea-text-to-sql) already pushes over SSH from this Mac.

**Discoveries**
- `Inputs/initialidea.md` was RTF (TextEdit's rich text format). It's converted to plain Markdown now, and the original is kept as `initialidea.rtf`.
- The spec names `pywinpty`, which only works on Windows. That's now resolved: use `pywinpty` on Windows and `ptyprocess` on macOS behind one interface.

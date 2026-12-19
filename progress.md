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
- [ ] Add screenshots to the README, **using demo data** (a fake `CLAUDE_CONFIG_DIR`/`CODEX_HOME`); real sessions contain personal/work text. Use `cdp.py` for the screenshots. (License done: MIT, chosen by the user on 2026-12-06.)
- [x] Phase 2 step 1: PTY layer, manager, secure WebSocket, resume/fork/new, and a basic dock (see Session 3). Committed 2694852.
- [ ] **User check of step 1 in a real browser:** resume a closed session, start a new one, switch tabs, minimize, reload the page (should reattach).
- [x] Phase 2 step 2 / Layer 1A: Codex terminals, per-session Codex status, fork labels (Session 5). Committed 063e1b7.
- [x] Layer 1B time shortcuts (Session 6). Committed 4908c1f; the user confirmed it works in their browser.
- [x] Cost + tokens (the token half of 1E) and the card grid (Session 7). Committed 29390ca.
- [x] User check: cost figures (Claude + Codex) and the side-by-side panels work in their browser ("exactly what I wanted").
- [x] Layer 1C keyboard switching: **dropped** at the user's request (2026-12-10).
- [x] Layer 1D project notes panel (Session 8). Committed 0cc8b64.
- [x] **Windows:** the user cloned the repo on the Windows laptop and it runs (2026-12-14). They'll fix the minor issues there.
- [x] Open-folder button (📁) per project (Session 9). Committed 0cc8b64.
- [x] Briefing view, v1 without AI (Session 10). Committed 70a77cd.
- [x] User check of the Briefing in their browser: "working great" (2026-12-14).
- [ ] On Windows: confirm the Briefing's git calls don't flash console windows, and that 📁 opens Explorer.
- [ ] Later: optional "✨ Summarize" button (`claude -p`, small model, cached by progress.md mtime), only if the plain briefing isn't enough.
- [x] "Waiting on Shan" rule added to `~/.codex/AGENTS.md` too (user asked, 2026-12-16), so Codex agents write it.
- [x] Resizable terminal dock (Session 11). Committed e914c59.
- [ ] **User check of 1D in their browser:** Notes button → panel, tabs, refresh, Esc; cards reflow beside it.
- [x] Rest of 1E: git status per project (in the Briefing cards).
- [ ] Keep `pricing.py` prices current (bump `PRICING_VERSION`). Add Codex model prices if the user wants them (only tokens today).
- [ ] Phase 2 step 3: dock polish (~~resizable height~~ done, close confirmation built into the page instead of `confirm()`, keyboard shortcuts, tab labels for new sessions).
- [ ] Find out which values Claude's `sessions/<pid>.json` `status` field takes besides `busy`. The code currently treats anything else as idle;
      a "waiting for approval" value would be useful for Phase 3.
- [ ] Decide whether a cleaned-up version of the spec (without employer details) should go in the repo as `docs/SPEC.md`, so it's available on the Windows clone.
- [x] Structure docs: `SECURITY.md` and `docs/OVERVIEW.md` (architecture lives in OVERVIEW for now).
- [ ] User: enable Private vulnerability reporting on GitHub (Settings → Security).
- [x] Frontend decided: plain HTML + JS.
- [x] Push the scaffolding commits to GitHub: pushed over SSH (`03e7628..56aef85`), and `main` tracks `origin/main`.
- [x] Phase 1: session log paths and formats on macOS (see Session 2). Real Codex session inspected.

---

## Session 11 (2026-12-16): Codex rule, resizable dock
**Done:** Added the "Waiting on Shan" line to the progress.md format in `~/.codex/AGENTS.md` (same wording as the Claude rule). The
terminal dock can be resized by dragging its top edge (see changes.md). Checked in headless Chrome with synthetic pointer events: drag
447→647 px, clamps at 140 px and window−90 px, ↓ key shrinks by 40, double-click resets, the size survives a reload.
**Decisions**
- Height saved per browser in localStorage, not on the server. *Why:* it's a view preference, like the sort order.
- Terminal ignores the pointer while dragging, and refits are debounced. *Why:* xterm would grab the drag, and every frame would resize the PTY.
**Next:** user tries the drag with a real terminal open; commit when asked.
**Waiting on Shan:** try dragging the dock edge with a terminal open, and say whether to commit.

---

## Session 10 (2026-12-14): Briefing view
**Done:** Committed the notes panel + folder button (0cc8b64). Built the Briefing start page (`briefing.py`, `/api/briefing`, see
changes.md). 96 tests pass, ruff clean. Headless Chrome on real data: 7 project cards, the two waiting on the user first, parser read all
four real progress.md styles. Added the "Waiting on Shan" line to the user's global `~/.claude/CLAUDE.md` progress.md format (user approved).
**Decisions**
- No AI in v1 (user's choice). *Why:* the agents already write the status report in progress.md; extracting it is instant and free.
- Opens on Briefing every time (user's choice); the filters belong to Sessions and are hidden there.
- Git via `--no-optional-locks`. *Why:* a plain `git status` can rewrite the index; Switchboard must not touch the user's repos.
- Git status lives in the Briefing card rather than the session panels. *Why:* that's where "is this committed?" matters.
**Learned:** a Pydantic request model defined *inside* `create_app` breaks FastAPI under `from __future__ import annotations`
(it can't resolve the name, so the body becomes a query param → 422). Keep request models at module level.
**Next:** the user confirmed it works ("working great"); committed and pushed. Then the Windows checks.
**Waiting on Shan:** whether Codex agents should get the same rule in `~/.codex/AGENTS.md`.

---

## Session 9 (2026-12-14): Open-folder button; Windows works; briefing view discussed
**Done:** 📁 button per project → `POST /api/open-folder` → Finder/Explorer (see changes.md). 88 tests pass. Not yet tried on Windows
(`os.startfile` path).
**User report:** the repo runs on the Windows laptop with minor issues they'll fix there.
**Decisions:** open-folder needs the token + Origin and only known session folders. *Why:* it acts on the machine, like the terminal endpoints.
**Discussing:** a "Briefing" view: per project, where we left off and the next step, read from progress.md and the sessions.

---

## Session 8 (2026-12-10): Layer 1D, project notes panel
**Asked:** skip 1C (keyboard), do 1D.
**Done:** `context.py` + two endpoints + a right-hand Notes panel (see changes.md). 87 tests pass, ruff clean. Headless-Chrome check on
real data: 2 projects get a Notes button, the panel shows progress.md with tabs for the other files, 20 task items rendered as boxes, no
console errors.
**Decisions**
- Render on the server with `markdown-it-py`, raw HTML **off**. *Why:* the files are untrusted text; no JS markdown library to vendor.
- Only session working folders + five fixed names; symlinks out of the project ignored; token required. *Why:* a file-by-path
  endpoint is the classic traversal hole, so it is as narrow as the feature needs.
- Images become `[image: alt]` and relative links stay as text. *Why:* loading README badges would be an outside network call, and
  relative links would resolve against the dashboard, not the project.
- Fetched on open plus a refresh button, not live. *Why:* the SSE stream tracks sessions, not project files; good enough for now.
- Panel sits beside the cards (page gets right padding) rather than over them; full width under 900 px.
**Learned:** markdown-it-py's `add_render_rule` functions receive the renderer as their first argument (5 args, not 4).

---

## Session 7 (2026-12-09): Cost first, and cards in a grid
**Asked:** see cost before anything else; squarish cards side by side instead of full-width rows.
**Decisions:**
- Tokens + an "est." API-equivalent dollar figure (user's choice). *Why:* neither tool writes a dollar amount, and on a subscription the
  API price isn't what you pay, so it's labelled an estimate everywhere and explained in tooltips.
- Prices live in `pricing.py`: Anthropic list prices (bundled API reference) and OpenAI's official pricing page
  (developers.openai.com/api/docs/pricing), both 2026-12-09. Third-party sites agreed for gpt-6.2-sol, but the official page is the source.
- Codex plan usage (% of 5h/weekly limits) shown in the header. *Why:* for subscription users it's the real "cost", and Codex logs it.
- Layout v2 (user feedback: project rows wasted space; they rarely run several sessions per project): project panels size to their cards
  and pack side by side, so single-session projects are one square panel; grouping and the +Claude/+Codex buttons stay. A flat
  no-grouping view is possible later if wanted.
**Discoveries:** Claude writes each reply as several entries with the same `message.id` and identical usage → dedupe by id. Subagent
transcripts carry their own usage (model ids can be dated, e.g. `claude-haiku-4-5-20251001`). Codex `token_count` totals are running sums;
`input_tokens` includes `cached_input_tokens`. **A fork's running total continues from its parent's** (fork's first total 58K, its own first request 20K, parent's total 38K), so count deltas. Real data: this project's main session ≈ $17 at API prices, almost all cache reads.
**Verified:** 77 tests pass, ruff clean, headless-Chrome screenshot on real data (cards, header totals, per-project cost, no console errors).

---

## Session 6 (2026-12-08): Layer 1B, time shortcuts
**Done:** When buttons, the sort toggle, Resume all, and activity spans (see changes.md). 64 tests pass and ruff is clean. Live check on real data: Today 1,
Yesterday 4 (including a session also used today, so spans work), Last 7 days 4, Gone quiet 1 project. `timeview.js` is served, and the page has the controls.
**User report: "Today/Yesterday do nothing".** Headless Chrome against the user's own server worked fine, so the cause was the user's **browser
cache**: it kept the old `app.js` (static files had no Cache-Control) while loading the new page. Fixed with `Cache-Control: no-cache` everywhere.
The user needs one hard refresh (Cmd+Shift+R) to drop the copy cached before the fix.
**Also found via screenshot:** an empty terminal dock covered half the page when no terminals were open (CSS `display` beat `[hidden]`). Fixed.

**Testing tool (new, worth reusing):** `scratchpad/cdp.py` drives headless Google Chrome over the DevTools protocol (the `websockets` package is
already a dependency): it loads the page, prints console errors, runs JS (clicks), and takes screenshots. Use it for every UI change instead of
asking the user to click through. The screenshots contain real session content: never commit them. README screenshots need **demo data** (a fake
`CLAUDE_CONFIG_DIR`/`CODEX_HOME`), because the real list includes personal and work-related prompts.

**Decisions**
- Days are the browser's *local* calendar days. "Last 7 days" = today + the 6 days before. *Why:* matches how people think about "yesterday"; DST-safe.
- Store activity spans (30-min gap) instead of only last activity. *Why:* correctness for Yesterday; reused by the Layer 3 daily log.
- Gone quiet = the project has no open session and its newest activity is 14+ days old; the threshold is the `QUIET_DAYS` constant. *Why:* agreed in the plan.
- Resume all only opens closed sessions (open ones need Fork, a deliberate choice), caps at 6, and confirms inline, not with `confirm()`.
- The sort choice is remembered; the time filter isn't. *Why:* a remembered filter would hide sessions on the next visit with no obvious reason.
- JS logic is tested through Node from pytest and skipped without Node. *Why:* no JS toolchain or build step, but the date maths deserves tests.

---

## Session 5 (2026-12-07): Layer 1A, Codex terminals
**Done:** Codex resume, fork and new all work with the bundled ChatGPT.app binary. Idle detection is now per session, and forks are labelled.
58 tests pass and ruff is clean. **Real end-to-end** through the server: resuming the user's Codex session rendered its history, the card went
idle and was linked to the terminal pid, Resume again reused the terminal, and after Close the card went back to closed.

**Discoveries (Codex 0.174)**
- On startup the TUI asks the terminal questions (`ESC[6n` cursor, `ESC[c` device attributes, `ESC[?u` kitty keyboard, OSC 10/11 colours) and waits
  for the answers. xterm.js answers them; a bare test PTY must answer them by hand or it hangs at "loading". Use `pyte` (installed only in the scratch
  folder, not a project dependency) to render screens in probes.
- **The TUI is a client of the app-server daemon** (`thread/resume` over a unix socket). It never holds the rollout open, so there's no file-based link
  from a process to its thread; the command line and start time are what's available.
- **Two clients can attach to one thread at once**, and both render correctly. The daemon is the only writer, so this is safe for Codex (unlike Claude).
  The block-and-Fork rule is kept for both tools anyway, for consistency (user decision from Session 3). Could be relaxed for Codex later.
- **`codex fork <id>` writes the new thread immediately, before any prompt** (Claude forks only on the first message). Its rollout has `forked_from_id` in
  `session_meta` and no messages. `threads` has no fork column. Testing left one empty fork, `01a253b9…`, in the user's Codex data; it's now hidden by
  the empty-fork rule (Switchboard never deletes the tools' data).
- Resume with nothing typed writes nothing (no new threads, rollouts unchanged). New with nothing typed creates no thread.
- The ChatGPT desktop app runs `codex … exec-server --remote …` permanently; it must never count as a client.
- On Windows, `node codex.js` wraps a `codex.exe` child; macOS `Path` doesn't split `\`, which the test caught.

**Decisions**
- Map processes to sessions by command line + start time, newest process first. *Why:* it's the only signal; it handles several new sessions in one folder.
- `resume --last` / picker: guess the most recently updated thread in that folder. *Why:* better than marking the whole folder.
- Hide closed forks that have no messages of their own. *Why:* matches hiding empty Claude sessions; Codex creates them eagerly.

**User test (real use):** the user started Codex in their own terminal (typed `CODEX`, so argv[0] is uppercase; still detected), and the card
correctly offered Fork. Fork worked, but it **exposed a bug**: the fork terminal was linked to the original session's card. Fixed (see changes.md).
Also seen: Codex is now installed at `~/.local/bin/codex` (on PATH), so Switchboard uses that instead of the ChatGPT.app copy.
A process started as `codex resume <id>` in the user's own shell keeps its args visible to psutil, so the mapping works for outside terminals too.

**Next:** 1B time shortcuts. Windows: re-check Codex process detection on the work laptop.

---

## Session 4 (2026-12-07): Docs and a security review
- The user asked for a security document and a general overview document, then commit and push.
- **Found while writing the threat model: no anti-framing headers.** The dashboard could have been shown in another site's
  hidden iframe (clickjacking), and because the real page carries the token, the token check alone didn't stop that.
  Fixed with `SecurityHeadersMiddleware`, plus a test. Checked live on uvicorn: headers present, SSE still streams, foreign Host still gets 400.
- **Clarified for the user:** Switchboard uses **no Claude/Codex SDK**. It reads the tools' files and runs the real CLIs in a PTY.
  *Why:* the goal is the user's own sessions with the real interface; no API keys, nothing reimplemented.
- **Known limits recorded in SECURITY.md:** the read-only GET endpoints have no token (protected by the Host check and no CORS),
  other local users on a shared machine could read the session list, and the token appears in the WS URL in the local console log.
- Docs added: `SECURITY.md` (root, so GitHub's Security tab shows it), `docs/OVERVIEW.md`. Both listed in CLAUDE.md.
- **Ideas the user picked (2026-12-07), being discussed:**
  - Waiting-on-me alerts (Phase 3).
  - Codex terminals.
  - Keyboard switching.
  - A **project context panel** that shows the project's `progress.md` (and similar files) instead of the chat history.
  - Per-project info: git status, tokens and cost.
- **User's own ideas:**
  - **Time-lens buttons:** yesterday's sessions, most recent, oldest.
  - **Obsidian vault tracker:** a folder per project for the main idea, key developments and deliverables, plus a daily log of
    what was worked on. Sessions update it, and the project's main file is updated when big decisions are made.
  - **Long term, an AI-assisted project manager:** spot promising unfinished projects and offer to resume them.
  - Open questions are in the chat reply: open vs. filter; who writes the vault; the note format; and opting into writes and `claude -p`.
- **To do (user):** enable *Private vulnerability reporting* in the GitHub repo settings (Settings → Security) so the
  "Report a vulnerability" button that SECURITY.md mentions exists.

---

## Session 3 (2026-12-07): Phase 2 plan (open and interact)

**Discoveries**
- Claude CLI (`/opt/homebrew/bin/claude`): `--resume <id>`, `--continue`, `--fork-session` (when resuming, creates a new session ID),
  `--session-id <uuid>`. Run it in the session's `cwd`, because transcripts are stored per project.
- **`codex` is not on PATH on this Mac.** The only Codex is bundled inside the ChatGPT app:
  `/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex` (`codex-cli 0.174.0-alpha.17`).
  Commands: `codex resume [SESSION_ID] [PROMPT]` (also `--last`), `codex fork`, `codex agents`. Whether two clients can attach
  to the same daemon thread is **still to verify**.

**Plan (approved)**
- Architecture: the server spawns the real CLI in a PTY (in the project folder) and streams it to **xterm.js** over a WebSocket.
  - `switchboard/terminal/`: a PTY interface with a `ptyprocess` (macOS) and a `pywinpty` (Windows) implementation, chosen in `platform.py`,
    plus `manager.py` (running terminals, a scrollback ring buffer per terminal, reader threads feeding asyncio).
  - `switchboard/launch.py`: builds the commands (`claude --resume <id>`, `claude`, `codex resume <id>`, `codex`, and the fork variants)
    and finds the programs: PATH, then known locations (ChatGPT.app bundle, Windows npm `.cmd` shims), then the
    `SWITCHBOARD_CLAUDE_BIN` / `SWITCHBOARD_CODEX_BIN` overrides. No shell, and only these two programs can be started.
  - API: `POST /api/terminals` (resume, new or fork), `GET /api/terminals`, `DELETE /api/terminals/{id}`, and a WebSocket at `/api/terminals/{id}/ws`.
  - UI: Resume, Fork and New buttons, and a terminal dock with tabs, minimize and close. **xterm.js stored under `static/vendor/`** (MIT, license
    included), with no CDN, to keep the no-outside-calls rule.
- **Security (required):** a random per-launch token, needed for state-changing requests and the WebSocket; an **Origin check** on the WebSocket and POST
  requests (browsers don't apply cross-site protections to WebSockets); the existing Host allowlist; and new sessions only in existing folders. Tests for each rejection.
- Build order: (1) PTY, manager, secure WS, and Claude resume and new session on macOS; (2) Codex program finding and resume; (3) dock UX with
  tabs, minimize, reattach and close confirmation; (4) Windows testing. Read-only history viewer afterwards.

**Step 1 done (2026-12-07)**
- Built as planned. 48 tests pass and ruff is clean. **Real end-to-end on macOS:** the live server launched real `claude` in a scratch folder, its
  startup screen (folder-trust prompt) streamed over the WebSocket, and DELETE ended the process with nothing left behind.
  No token and a foreign Origin were both rejected with 403, on POST and on the WebSocket.
- `/api/tools` finds both CLIs on this Mac (Codex through the ChatGPT.app bundle).
- **Found and fixed: the real server couldn't serve WebSockets.** Uvicorn needs the `websockets` package, which was missing. TestClient
  bypasses uvicorn, so the unit tests couldn't catch it. *Lesson:* always do one live end-to-end run for anything that uses WebSockets.
- **Found: shebangs can't contain paths with spaces** (the venv lives under "Multi Agent Dashboard"). Only the test fake CLI was affected; it now
  uses `#!/usr/bin/env python3`. Relevant if we ever generate scripts.
- **Known risk, accepted:** Python 3.12+ warns that `forkpty()` in a multi-threaded process may deadlock the child. ptyprocess does
  this, as do Jupyter's terminals. The warning is filtered in pytest. If hangs ever show up when spawning, switch to `subprocess` with `pty.openpty()`.
- New sessions: the terminal's `session_id` is filled in by matching the child pid against Claude's `sessions/<pid>.json` (the PTY execs
  `claude` directly, so the pids match).
- Windows: `pty_windows.py` is written but **untested**. `.cmd` shims run through `cmd /c`. The API terminal tests are skipped on Windows
  until a Windows fake CLI exists.

**Decisions**
- Resuming a session that's **already open elsewhere is blocked**, and the user is offered **Fork** instead (`claude --resume <id> --fork-session` / `codex fork`).
  *Why:* two processes writing to one session can corrupt its history.
- Terminals **survive closing the tab**: closing it only detaches, and reopening reattaches with scrollback. Stopping the server ends them, and the sessions
  can be resumed again. *Why:* so a running turn isn't lost by accident.
- The read-only chat history viewer comes **after** the terminal. *Why:* resuming already replays the conversation, so ship the core first.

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

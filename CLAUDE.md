# CLAUDE.md: instructions for the coding agent

## Project
**Switchboard**: "lots of sessions, one place, and you plug into the one that needs you."
A local-only web dashboard that discovers every Claude Code and Codex session across all
project folders (active, idle and closed), shows them grouped by project, and lets the user
resume any session in an in-browser terminal. Later it will flag sessions that are waiting on the user.
Full spec: `Inputs/initialidea.md` (local only, git-ignored, not in the public repo).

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
- PTY: the spec says `pywinpty` (Windows), but development is on **macOS**. Use `ptyprocess`
  or the standard-library `pty` module (not decided yet, see progress.md).

### Commands
_Fill these in once the code exists._
- Install: TBD
- Run: TBD
- Test: TBD
- Lint/format: TBD

## Other docs
More structure docs (e.g. `ARCHITECTURE.md`) may be added later. List each one here
with a one-line description when it's created.
- `progress.md`: session log, decisions, discoveries, open items
- `changes.md`: code change log linked to commits

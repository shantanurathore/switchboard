# Progress log

Working memory for this project. Read it at the start of every session.
Newest session at the top. Each session lists what was **done**, the **decisions** (with why),
the **discoveries**, and the **next steps**.

## Open items / next steps
- [ ] Re-save `Inputs/initialidea.md` as plain text. It's currently RTF, despite the `.md` extension.
- [ ] Phase 1: check the exact paths and file formats of Claude Code (`~/.claude`) and Codex (`~/.codex`) session logs.
- [ ] Decide the PTY library for macOS: `ptyprocess` or stdlib `pty` (the spec's `pywinpty` is Windows-only).
- [ ] Decide the frontend: plain HTML or React.
- [ ] Discuss whether to add more structure docs (e.g. `ARCHITECTURE.md`).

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

**Discoveries**
- `Inputs/initialidea.md` is RTF (TextEdit's rich text format), not Markdown.
- The development machine is macOS, but the spec names `pywinpty`, which only works on Windows.

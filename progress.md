# Progress log

Working memory for this project. Read it at the start of every session.
Newest session at the top. Each session lists what was **done**, the **decisions** (with why),
the **discoveries**, and the **next steps**.

## Open items / next steps
- [ ] Push the scaffolding commits to GitHub (remote switched to SSH and waiting on the user's push).
- [ ] Phase 1: check the exact paths and file formats of Claude Code (`~/.claude`) and Codex (`~/.codex`) session logs on **both macOS and Windows**.
- [ ] Design the cross-platform PTY layer: `pywinpty` (Windows) + `ptyprocess` (macOS) behind one interface.
- [ ] Decide whether a cleaned-up version of the spec (without employer details) should go in the repo as `docs/SPEC.md`, so it's available on the Windows clone.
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
- **The app must run on both Windows and macOS.** Development happens on the MacBook, and the code is pulled onto a Windows laptop through GitHub.
  *Why:* the user works on both machines. The rules for this are in CLAUDE.md under "Cross-platform", and `.gitattributes` normalizes line endings.
- The git remote now uses SSH (`git@github.com:shantanurathore/switchboard.git`). *Why:* HTTPS push failed because no
  credentials were stored, and the user's other project (synthea-text-to-sql) already pushes over SSH from this Mac.

**Discoveries**
- `Inputs/initialidea.md` was RTF (TextEdit's rich text format). It's converted to plain Markdown now, and the original is kept as `initialidea.rtf`.
- The spec names `pywinpty`, which only works on Windows. That's now resolved: use `pywinpty` on Windows and `ptyprocess` on macOS behind one interface.

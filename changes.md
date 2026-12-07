# Changes log

A record of every code change, kept alongside git history. Newest entry at the top.

Entry format:
```
### YYYY-MM-DD: <short title>
- **Files:** ...
- **What:** ...
- **Why:** ...
- **Commit:** <hash> (or "uncommitted")
```

---

### 2026-12-06: Cross-platform requirement (Windows + macOS)
- **Files:** `CLAUDE.md`, `.gitattributes` (new), `progress.md`, `changes.md`
- **What:** Added a "Cross-platform" section to CLAUDE.md (pathlib, per-OS PTY behind one interface, environment-marker
  dependencies, UTF-8, test notes) and a `.gitattributes` that normalizes line endings to LF, with CRLF for Windows scripts.
- **Why:** The project is developed on macOS and also used on a Windows laptop.
- **Commit:** uncommitted

### 2026-12-06: Initial project scaffolding
- **Files:** `CLAUDE.md`, `progress.md`, `changes.md`, `.gitignore`
- **What:** Added agent instructions, the session progress log, this change log, and Python/macOS ignores (including `Inputs/`).
- **Why:** Set up the working conventions before writing any code.
- **Commit:** d43f6aa

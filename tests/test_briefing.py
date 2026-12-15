"""Briefing: progress.md parsing (the formats projects use), git status parsing, the endpoint."""

import subprocess

import pytest
from conftest import claude_msg, write_jsonl
from fastapi.testclient import TestClient

from switchboard import briefing
from switchboard.api import create_app
from switchboard.cache import ParseCache
from switchboard.store import SessionStore

INLINE = """# Progress log

## Open items / next steps
- [x] Phase 1 shipped.
- [ ] **Test on Windows:** run the quick start,
      confirm the paths.
- [ ] Add screenshots.

---

## Session 9 (2026-12-14): Folder button
**Done:** 📁 button per project. 88 tests pass.
**Decisions:** needs the token. *Why:* it acts on the machine.
**Next:** design the briefing view.
**Waiting on Shan:** approve the [design](https://example.com).

## Session 8 (2026-12-10): Notes panel
**Done:** old work that must not show.
"""

BLOCKS = """# Progress

## 2026-12-13 · Financial simulation

**Done**
- Compared adjustments with the baseline.
- Loaded charges into PostgreSQL
  and checked three seeds.

**Decisions**
- Isolate financial draws.

**Next**
- Compare receipts by month.

**Waiting on Shan**
- Nothing.
"""

DOTTED = """# Congress tracker progress

## 2026-12-10

- **Done** · Created the database.
- **Decisions** · Published the README first.
- **Next** · Study bill journeys.
"""


def test_inline_labels_and_open_items():
    p = briefing.parse_progress(INLINE)
    assert p["heading"] == "Session 9 (2026-12-14): Folder button"
    assert p["done"] == ["📁 button per project. 88 tests pass."]
    assert p["decisions"] == ["needs the token. Why: it acts on the machine."]
    assert p["next"] == ["design the briefing view."]
    assert p["waiting"] == "approve the design."
    assert p["open_items"] == [
        "Test on Windows: run the quick start, confirm the paths.",
        "Add screenshots.",
    ]
    assert p["open_count"] == 2


def test_label_blocks_with_bullets():
    p = briefing.parse_progress(BLOCKS)
    assert p["heading"] == "2026-12-13 · Financial simulation"
    assert p["done"] == [
        "Compared adjustments with the baseline.",
        "Loaded charges into PostgreSQL and checked three seeds.",
    ]
    assert p["next"] == ["Compare receipts by month."]
    assert p["waiting"] == "Nothing."
    assert p["open_items"] == [] and p["open_count"] == 0


def test_bulleted_dot_labels():
    p = briefing.parse_progress(DOTTED)
    assert p["done"] == ["Created the database."]
    assert p["next"] == ["Study bill journeys."]
    assert p["waiting"] is None


def test_empty_or_unstructured_file():
    assert briefing.parse_progress("just some notes")["heading"] is None
    assert briefing.parse_progress("")["done"] == []


def test_progress_summary_is_cached_until_the_file_changes(tmp_path):
    f = tmp_path / "progress.md"
    f.write_text(DOTTED, encoding="utf-8")
    first = briefing.progress_summary(tmp_path)
    assert briefing.progress_summary(tmp_path) is first
    f.write_text(DOTTED.replace("Study bill journeys.", "Ship it. Now."), encoding="utf-8")
    assert briefing.progress_summary(tmp_path)["next"] == ["Ship it. Now."]
    assert briefing.progress_summary(tmp_path / "missing") is None


def test_git_status_parsing():
    out = "## main...origin/main [ahead 2, behind 1]\n M a.py\n?? new.txt\n"
    assert briefing.parse_git_status(out) == {
        "branch": "main",
        "changed": 2,
        "untracked": 1,
        "ahead": 2,
        "behind": 1,
        "upstream": True,
    }
    assert briefing.parse_git_status("## No commits yet on main\n")["branch"] == "main"
    assert briefing.parse_git_status("## HEAD (no branch)\n")["branch"] is None
    local = briefing.parse_git_status("## feature\n")
    assert local["branch"] == "feature" and not local["upstream"] and local["changed"] == 0


def _git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


@pytest.mark.skipif(
    subprocess.run(["git", "--version"], capture_output=True).returncode != 0,
    reason="git not installed",
)
def test_git_summary_on_a_real_repo(tmp_path, monkeypatch):
    monkeypatch.setattr(briefing, "GIT_TTL", 0)
    _git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "a.txt").write_text("a")
    _git(tmp_path, "add", "a.txt")
    _git(
        tmp_path,
        "-c",
        "user.name=T",
        "-c",
        "user.email=t@example.invalid",
        "commit",
        "-qm",
        "first commit",
    )
    (tmp_path / "b.txt").write_text("b")
    g = briefing.git_summary(tmp_path)
    assert g["branch"] == "main" and g["changed"] == 1 and g["untracked"] == 1
    assert g["last_commit"]["subject"] == "first commit"
    assert briefing.git_summary(tmp_path / "nope") is None


def test_briefing_endpoint(tmp_path):
    project = tmp_path / "proj"
    project.mkdir()
    (project / "progress.md").write_text(INLINE, encoding="utf-8")
    home = tmp_path / ".claude"
    write_jsonl(
        home / "projects" / "-proj" / "44444444-4444-4444-8444-444444444444.jsonl",
        [claude_msg("user", "hello", "2026-01-01T10:00:00Z", cwd=str(project))],
    )
    store = SessionStore(home, tmp_path / ".codex", ParseCache(), codex_processes=list)
    store.refresh()
    with TestClient(create_app(store, background=False, token="t")) as c:
        assert c.get("/api/briefing").status_code == 403  # token required
        data = c.get("/api/briefing", headers={"x-switchboard-token": "t"}).json()["projects"]
    assert list(data) == [str(project)]
    assert data[str(project)]["progress"]["waiting"] == "approve the design."
    assert data[str(project)]["git"] is None  # not a repo

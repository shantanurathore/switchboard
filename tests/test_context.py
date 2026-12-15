"""Project notes panel: which files are found, safe rendering, and the API's access rules."""

import os
import sys

import pytest
from conftest import claude_msg, write_jsonl
from fastapi.testclient import TestClient

from switchboard import context
from switchboard.api import create_app
from switchboard.cache import ParseCache
from switchboard.store import SessionStore

TOKEN = "test-token"
AUTH = {"x-switchboard-token": TOKEN, "origin": "http://testserver"}
SID = "33333333-3333-4333-8333-333333333333"


def test_finds_listed_files_in_display_order(tmp_path):
    (tmp_path / "README.md").write_text("# r")
    (tmp_path / "progress.md").write_text("# p")
    (tmp_path / "notes.md").write_text("not listed")
    (tmp_path / "CLAUDE.md").mkdir()  # a folder with the right name isn't a file
    assert context.list_files(tmp_path) == ["progress.md", "README.md"]


def test_names_match_case_insensitively(tmp_path):
    (tmp_path / "readme.md").write_text("# r")
    assert context.list_files(tmp_path) == ["README.md"]
    assert context.read_file(tmp_path, "README.md")["html"].startswith("<h1>r</h1>")


def test_raw_html_is_escaped_and_unsafe_links_dropped(tmp_path):
    (tmp_path / "progress.md").write_text(
        "<script>alert(1)</script>\n\n<img src=x onerror=alert(1)>\n\n"
        "[bad](javascript:alert(1)) [file](file:///etc/passwd) [ok](https://example.com)\n\n"
        "![badge](https://img.shields.io/x.svg)\n"
    )
    html = context.read_file(tmp_path, "progress.md")["html"]
    assert "<script" not in html and "<img" not in html
    assert "&lt;script&gt;" in html
    assert 'href="javascript' not in html and 'href="file' not in html
    assert '<a href="https://example.com">ok</a>' in html
    assert "[image: badge]" in html  # images aren't loaded (no outside network calls)


def test_task_lists_become_boxes(tmp_path):
    (tmp_path / "progress.md").write_text("- [ ] todo\n- [x] done\n")
    html = context.read_file(tmp_path, "progress.md")["html"]
    assert '<li class="task">' in html and '<li class="task done">' in html


def test_unlisted_names_are_refused(tmp_path):
    (tmp_path / "secret.md").write_text("x")
    for name in ("secret.md", "../progress.md", "progress.md/../secret.md"):
        with pytest.raises(context.ContextError):
            context.read_file(tmp_path, name)
    with pytest.raises(FileNotFoundError):
        context.read_file(tmp_path, "progress.md")


def test_large_files_are_not_rendered(tmp_path, monkeypatch):
    monkeypatch.setattr(context, "MAX_BYTES", 10)
    (tmp_path / "progress.md").write_text("x" * 50)
    result = context.read_file(tmp_path, "progress.md")
    assert result["too_large"] and result["html"] is None and result["size"] == 50


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks need extra rights on Windows")
def test_symlink_leaving_the_project_is_ignored(tmp_path):
    project, outside = tmp_path / "proj", tmp_path / "outside"
    project.mkdir()
    outside.mkdir()
    (outside / "private.txt").write_text("secret")
    os.symlink(outside / "private.txt", project / "progress.md")
    (project / "notes").mkdir()
    (project / "notes" / "readme.md").write_text("inside")
    os.symlink(project / "notes" / "readme.md", project / "README.md")  # stays inside: fine
    assert context.list_files(project) == ["README.md"]
    with pytest.raises(FileNotFoundError):
        context.read_file(project, "progress.md")


@pytest.fixture
def client(tmp_path):
    project = tmp_path / "proj"
    project.mkdir()
    (project / "progress.md").write_text("# Progress\n")
    (tmp_path / "other").mkdir()
    (tmp_path / "other" / "progress.md").write_text("# not a known project")
    home = tmp_path / ".claude"
    write_jsonl(
        home / "projects" / "-proj" / f"{SID}.jsonl",
        [claude_msg("user", "hello", "2026-01-01T10:00:00Z", cwd=str(project))],
    )
    store = SessionStore(home, tmp_path / ".codex", ParseCache(), codex_processes=list)
    store.refresh()
    with TestClient(create_app(store, background=False, token=TOKEN)) as c:
        c.project = project
        c.other = tmp_path / "other"
        yield c


def test_api_index_lists_known_projects(client):
    assert client.get("/api/context").json() == {"projects": {str(client.project): ["progress.md"]}}


def test_api_file_renders(client):
    params = {"project": str(client.project), "name": "progress.md"}
    r = client.get("/api/context/file", params=params, headers=AUTH)
    assert r.status_code == 200
    assert r.json()["html"].startswith("<h1>Progress</h1>")


def test_api_file_rules(client):
    def get(project, name, headers=AUTH):
        params = {"project": str(project), "name": name}
        return client.get("/api/context/file", params=params, headers=headers)

    assert get(client.project, "progress.md", headers={}).status_code == 403  # token required
    assert get(client.other, "progress.md").status_code == 404  # folder isn't a session's project
    assert get(client.project / ".." / "other", "progress.md").status_code == 404
    assert get(client.project, "../other/progress.md").status_code == 400
    assert get(client.project, "pyproject.toml").status_code == 400
    assert get(client.project, "README.md").status_code == 404
    cross = {**AUTH, "origin": "http://evil.example"}
    assert get(client.project, "progress.md", headers=cross).status_code == 403


def test_open_folder_only_for_known_projects(client, monkeypatch):
    opened = []
    monkeypatch.setattr("switchboard.platform.open_folder", opened.append)
    url = "/api/open-folder"
    assert client.post(url, json={"project": str(client.project)}).status_code == 403  # no token
    cross = {**AUTH, "origin": "http://evil.example"}
    assert client.post(url, json={"project": str(client.project)}, headers=cross).status_code == 403
    assert client.post(url, json={"project": str(client.other)}, headers=AUTH).status_code == 404
    ok = client.post(url, json={"project": str(client.project)}, headers=AUTH)
    assert ok.json() == {"ok": True}
    assert [str(p) for p in opened] == [str(client.project)]

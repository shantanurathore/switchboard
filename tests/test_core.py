from conftest import claude_msg, write_jsonl
from fastapi.testclient import TestClient

from switchboard import platform
from switchboard.api import create_app
from switchboard.cache import ParseCache
from switchboard.models import clip, project_name
from switchboard.store import SessionStore


def test_cache_reparses_only_on_change(tmp_path):
    f = tmp_path / "a.jsonl"
    f.write_text("one")
    calls = []

    def parser(path):
        calls.append(path)
        return {"text": path.read_text()}

    cache = ParseCache(tmp_path / "cache.sqlite")
    assert cache.get_or_parse(f, parser, "v1") == {"text": "one"}
    assert cache.get_or_parse(f, parser, "v1") == {"text": "one"}
    assert len(calls) == 1
    f.write_text("two!")
    assert cache.get_or_parse(f, parser, "v1") == {"text": "two!"}
    assert cache.get_or_parse(f, parser, "v2") == {"text": "two!"}  # parser upgrade
    assert len(calls) == 3


def test_project_name_handles_both_separators():
    assert project_name("/Users/me/projects/Multi Agent Dashboard") == "Multi Agent Dashboard"
    assert project_name("C:\\Users\\me\\code\\switchboard\\") == "switchboard"
    assert project_name("") == "(unknown)"


def test_clip():
    assert clip("  a \n b  ", 10) == "a b"
    assert clip("abcdefghij", 5) == "abcd…"


def test_env_overrides(monkeypatch, tmp_path):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "c"))
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "x"))
    monkeypatch.setenv("SWITCHBOARD_DATA_DIR", str(tmp_path / "d"))
    assert platform.claude_home() == tmp_path / "c"
    assert platform.codex_home() == tmp_path / "x"
    assert platform.app_data_dir() == tmp_path / "d"


def _store(tmp_path):
    home = tmp_path / ".claude"
    write_jsonl(
        home / "projects" / "-p" / "s1.jsonl",
        [claude_msg("user", "hello", "2026-01-01T10:00:00Z", cwd="/p")],
    )
    store = SessionStore(home, tmp_path / ".codex", ParseCache(), client_cwds=set)
    store.refresh()
    return store


def test_store_version_only_bumps_on_change(tmp_path):
    store = _store(tmp_path)
    assert store.version == 1
    store.refresh()
    assert store.version == 1


def test_api_lists_sessions_and_rejects_foreign_hosts(tmp_path):
    client = TestClient(create_app(_store(tmp_path), background=False))
    data = client.get("/api/sessions").json()
    assert [s["session_id"] for s in data["sessions"]] == ["s1"]
    assert data["sessions"][0]["project_name"] == "p"
    assert client.get("/").status_code == 200
    assert client.get("/api/sessions", headers={"host": "evil.example"}).status_code == 400


def test_every_response_forbids_framing(tmp_path):
    """Clickjacking guard: no other site may embed the dashboard in an iframe."""
    client = TestClient(create_app(_store(tmp_path), background=False))
    for response in (
        client.get("/"),
        client.get("/app.js"),
        client.get("/api/sessions"),
        client.get("/api/sessions", headers={"host": "evil.example"}),  # rejected, still guarded
    ):
        assert response.headers["x-frame-options"] == "DENY"
        assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
        assert response.headers["x-content-type-options"] == "nosniff"
        assert "access-control-allow-origin" not in response.headers

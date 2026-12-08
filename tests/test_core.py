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
    store = SessionStore(home, tmp_path / ".codex", ParseCache(), codex_processes=list)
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


def test_page_files_are_revalidated_not_served_stale(tmp_path):
    """Regression: a browser kept an old app.js after an update, so new buttons did nothing."""
    client = TestClient(create_app(_store(tmp_path), background=False))
    js = client.get("/app.js")
    assert js.headers["cache-control"] == "no-cache"
    assert "etag" in js.headers  # re-checks stay cheap: 304 when unchanged
    again = client.get("/app.js", headers={"if-none-match": js.headers["etag"]})
    assert again.status_code == 304
    assert client.get("/").headers["cache-control"] == "no-store"  # page carries the token


class _FakeProc:
    def __init__(self, pid, ppid, name, cmdline, cwd="/work/alpha"):
        self.info = {"pid": pid, "ppid": ppid, "name": name, "cmdline": cmdline, "create_time": 1.0}
        self._cwd = cwd

    def cwd(self):
        return self._cwd


def test_codex_processes_finds_clients_and_skips_wrappers(monkeypatch):
    from switchboard import platform

    procs = [
        _FakeProc(10, 1, "codex", ["/opt/bin/codex", "resume", "abc"]),
        # npm on Windows: node wrapper (kept) starting the real binary (skipped as a child)
        _FakeProc(20, 1, "node.exe", ["node.exe", "C:\\npm\\codex.js", "-m", "o3"]),
        _FakeProc(21, 20, "codex.exe", ["C:\\npm\\codex.exe", "-m", "o3"]),
        _FakeProc(30, 1, "python", ["python", "codex_notes.py"]),  # not codex
        _FakeProc(40, 1, "codex", []),  # command line hidden by the OS
    ]
    monkeypatch.setattr(platform.psutil, "process_iter", lambda attrs: iter(procs))
    found = {p.pid: p.args for p in platform.codex_processes()}
    assert found == {10: ("resume", "abc"), 20: ("-m", "o3"), 40: ()}


def test_activity_spans_split_on_long_pauses():
    from switchboard.sources import SPAN_GAP_SECONDS, activity_spans

    gap = SPAN_GAP_SECONDS
    times = [101 + gap, 0, 100, 101 + 2 * gap]  # unsorted on purpose
    # 100 -> 100+gap+1 is just over the gap: new span; a pause of exactly `gap` doesn't split
    assert activity_spans(times) == [[0, 100], [101 + gap, 101 + 2 * gap]]
    assert activity_spans([]) == []

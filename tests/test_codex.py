from conftest import dead_pid, make_codex_daemon, make_codex_db, write_jsonl

from switchboard.platform import normalize_path
from switchboard.sources import codex


def _rollout(home, tid, turn_open=False):
    entries = [
        {
            "type": "session_meta",
            "timestamp": "2026-01-01T10:00:00Z",
            "payload": {"id": tid, "cwd": "/work/alpha"},
        },
        {
            "type": "response_item",
            "timestamp": "2026-01-01T10:00:01Z",
            "payload": {
                "type": "message",
                "role": "developer",
                "content": [{"type": "input_text", "text": "system rules"}],
            },
        },
        {
            "type": "response_item",
            "timestamp": "2026-01-01T10:00:02Z",
            "payload": {
                "type": "message",
                "role": "user",
                "content": [{"type": "input_text", "text": "<environment_context>x"}],
            },
        },
        {
            "type": "response_item",
            "timestamp": "2026-01-01T10:00:03Z",
            "payload": {
                "type": "message",
                "role": "user",
                "content": [{"type": "input_text", "text": "Refactor the module"}],
            },
        },
        {
            "type": "event_msg",
            "timestamp": "2026-01-01T10:00:04Z",
            "payload": {"type": "task_started"},
        },
    ]
    if not turn_open:
        entries.append(
            {
                "type": "event_msg",
                "timestamp": "2026-01-01T10:00:09Z",
                "payload": {"type": "task_complete", "last_agent_message": "Done refactoring."},
            }
        )
    entries.append({"type": "brand_new_type", "timestamp": "2026-01-01T10:00:10Z", "payload": {}})
    return write_jsonl(home / "sessions" / "2026" / "01" / "01" / f"rollout-x-{tid}.jsonl", entries)


def _thread(home, tid, **extra):
    return {
        "id": tid,
        "rollout_path": str(_rollout(home, tid, extra.pop("turn_open", False))),
        "cwd": "/work/alpha",
        "name": f"Task {tid}",
        "preview": "Refactor the module",
        "archived": 0,
        "thread_source": "user",
        "created_at_ms": 1_000_000,
        "updated_at_ms": 2_000_000,
        "recency_at_ms": 3_000_000,
        **extra,
    }


def test_closed_session_summary(tmp_path, cache):
    home = tmp_path / ".codex"
    make_codex_db(home, [_thread(home, "t1")])
    [s] = codex.list_sessions(home, cache, client_cwds=set())
    assert (s.tool, s.session_id, s.title, s.status) == ("codex", "t1", "Task t1", "closed")
    assert s.last_message == "Done refactoring."
    assert s.last_message_role == "assistant"
    assert s.project_name == "alpha"
    assert s.last_activity == codex.parse_iso("2026-01-01T10:00:10Z")


def test_skips_archived_and_subagent_threads(tmp_path, cache):
    home = tmp_path / ".codex"
    make_codex_db(
        home,
        [
            _thread(home, "keep"),
            _thread(home, "arch", archived=1),
            _thread(home, "sub", thread_source="subagent"),
            _thread(home, "child", attached_thread_parent_id="keep"),
        ],
    )
    assert [s.session_id for s in codex.list_sessions(home, cache, set())] == ["keep"]


def test_idle_when_client_runs_in_folder(tmp_path, cache):
    home = tmp_path / ".codex"
    make_codex_db(home, [_thread(home, "t1")])
    [s] = codex.list_sessions(home, cache, {normalize_path("/work/alpha")})
    assert s.status == "idle"


def test_open_turn_is_active_even_when_detached(tmp_path, cache, live_pid):
    home = tmp_path / ".codex"
    make_codex_db(home, [_thread(home, "t1", turn_open=True)])
    make_codex_daemon(home, live_pid)
    [s] = codex.list_sessions(home, cache, client_cwds=set())  # no terminal attached
    assert s.status == "active"
    assert s.last_message == "Refactor the module"
    assert s.last_message_role == "user"


def test_open_turn_with_dead_daemon_is_closed(tmp_path, cache):
    home = tmp_path / ".codex"
    make_codex_db(home, [_thread(home, "t1", turn_open=True)])
    make_codex_daemon(home, dead_pid())
    [s] = codex.list_sessions(home, cache, set())
    assert s.status == "closed"


def test_missing_rollout_falls_back_to_preview(tmp_path, cache):
    home = tmp_path / ".codex"
    t = _thread(home, "t1")
    t["rollout_path"] = str(home / "gone.jsonl")
    make_codex_db(home, [t])
    [s] = codex.list_sessions(home, cache, set())
    assert s.last_message == "Refactor the module"


def test_picks_newest_state_db(tmp_path):
    home = tmp_path / ".codex"
    home.mkdir()
    for name in ("state_4.sqlite", "state_12.sqlite", "state_5.sqlite", "state_x.sqlite"):
        (home / name).touch()
    assert codex.find_state_db(home).name == "state_12.sqlite"


def test_no_database_is_empty(tmp_path, cache):
    assert codex.list_sessions(tmp_path, cache, set()) == []

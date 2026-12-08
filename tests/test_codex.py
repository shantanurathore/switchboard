from conftest import dead_pid, make_codex_daemon, make_codex_db, write_jsonl

from switchboard.platform import CodexProcess, normalize_path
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
    [s] = codex.list_sessions(home, cache, processes=[])
    assert (s.tool, s.session_id, s.title, s.status) == ("codex", "t1", "Task t1", "closed")
    assert s.last_message == "Done refactoring."
    assert s.last_message_role == "assistant"
    assert s.project_name == "alpha"
    assert s.last_activity == codex.parse_iso("2026-01-01T10:00:10Z")
    start, end = codex.parse_iso("2026-01-01T10:00:00Z"), codex.parse_iso("2026-01-01T10:00:10Z")
    assert s.activity == [[start, end]]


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
    assert [s.session_id for s in codex.list_sessions(home, cache, [])] == ["keep"]


ID_A = "01a24eff-d977-7490-94e0-44e9e7fdcc0a"
ID_B = "01a24eff-d977-7490-94e0-44e9e7fdcc0b"
ID_C = "01a24eff-d977-7490-94e0-44e9e7fdcc0c"


def _proc(*args, pid=100, started=5_000.0, cwd="/work/alpha"):
    return CodexProcess(pid=pid, cwd=normalize_path(cwd), args=tuple(args), started_at=started)


def _three_threads(home):
    """A (old), B (newer), C (created at t=6000 s, after a process started at 5000 s)."""
    make_codex_db(
        home,
        [
            _thread(home, ID_A, created_at_ms=1_000_000, updated_at_ms=1_500_000),
            _thread(home, ID_B, created_at_ms=2_000_000, updated_at_ms=4_000_000),
            _thread(home, ID_C, created_at_ms=6_000_000, updated_at_ms=6_500_000),
        ],
    )


def _statuses(home, cache, processes):
    return {s.session_id: s.status for s in codex.list_sessions(home, cache, processes)}


def test_resume_by_id_marks_only_that_session_idle(tmp_path, cache):
    home = tmp_path / ".codex"
    _three_threads(home)
    procs = [_proc("-c", 'model="x"', "resume", ID_A, pid=42)]
    assert _statuses(home, cache, procs) == {ID_A: "idle", ID_B: "closed", ID_C: "closed"}
    [a] = [s for s in codex.list_sessions(home, cache, procs) if s.session_id == ID_A]
    assert a.pid == 42  # lets the dashboard link a terminal to its session


def test_new_session_claims_the_thread_created_after_it_started(tmp_path, cache):
    home = tmp_path / ".codex"
    _three_threads(home)
    assert _statuses(home, cache, [_proc()]) == {ID_A: "closed", ID_B: "closed", ID_C: "idle"}
    # `codex fork <id>` and a prompt argument behave the same way
    assert _statuses(home, cache, [_proc("fork", ID_A)])[ID_C] == "idle"
    assert _statuses(home, cache, [_proc("fix the tests")])[ID_C] == "idle"


def test_new_session_before_first_prompt_opens_nothing(tmp_path, cache):
    home = tmp_path / ".codex"
    _three_threads(home)
    late = _proc(started=9_000.0)  # started after every thread: its own isn't written yet
    assert set(_statuses(home, cache, [late]).values()) == {"closed"}


def test_two_new_sessions_in_one_folder_each_claim_their_own(tmp_path, cache):
    home = tmp_path / ".codex"
    _three_threads(home)
    procs = [_proc(pid=1, started=1_500.0), _proc(pid=2, started=5_000.0)]
    sessions = {s.session_id: s for s in codex.list_sessions(home, cache, procs)}
    assert (sessions[ID_B].pid, sessions[ID_C].pid) == (1, 2)
    assert sessions[ID_A].status == "closed"


def test_resume_last_guesses_most_recent_in_folder(tmp_path, cache):
    home = tmp_path / ".codex"
    _three_threads(home)
    assert _statuses(home, cache, [_proc("resume", "--last")])[ID_C] == "idle"


def test_other_folder_and_cd_option(tmp_path, cache):
    home = tmp_path / ".codex"
    _three_threads(home)
    elsewhere = _proc(cwd="/work/beta")
    assert set(_statuses(home, cache, [elsewhere]).values()) == {"closed"}
    moved = _proc("--cd", "/work/alpha", cwd="/work/beta")
    assert _statuses(home, cache, [moved])[ID_C] == "idle"


def test_background_services_are_ignored(tmp_path, cache):
    home = tmp_path / ".codex"
    _three_threads(home)
    procs = [
        _proc("app-server", "--listen", "unix://"),
        _proc("-c", 'forced_login_method="chatgpt"', "exec-server", "--remote", "x"),
        _proc("login"),
    ]
    assert set(_statuses(home, cache, procs).values()) == {"closed"}


def test_read_client_args():
    assert codex.read_client_args([]) == ("new", None, None)
    assert codex.read_client_args(["resume", ID_A, "continue"]) == ("resume", ID_A, None)
    assert codex.read_client_args(["-m", "resume", "resume", "name"]) == ("resume", "name", None)
    assert codex.read_client_args(["-C", "/x", "fork", ID_A]) == ("new", None, "/x")
    assert codex.read_client_args(["mcp-server"]) is None


def _fork_rollout(home, tid, parent, with_message):
    entries = [
        {
            "type": "session_meta",
            "timestamp": "2026-01-02T10:00:00Z",
            "payload": {"id": tid, "cwd": "/work/alpha", "forked_from_id": parent},
        },
        {"type": "event_msg", "timestamp": "2026-01-02T10:00:00Z", "payload": {"type": "x"}},
    ]
    if with_message:
        entries.append(
            {
                "type": "response_item",
                "timestamp": "2026-01-02T10:01:00Z",
                "payload": {
                    "type": "message",
                    "role": "user",
                    "content": [{"type": "input_text", "text": "Try another approach"}],
                },
            }
        )
    return write_jsonl(home / "sessions" / f"rollout-f-{tid}.jsonl", entries)


def test_forks_are_labelled_and_unused_forks_hidden(tmp_path, cache):
    home = tmp_path / ".codex"
    used = _thread(home, ID_B)
    used["rollout_path"] = str(_fork_rollout(home, ID_B, ID_A, with_message=True))
    unused = _thread(home, ID_C)
    unused["rollout_path"] = str(_fork_rollout(home, ID_C, ID_A, with_message=False))
    make_codex_db(home, [_thread(home, ID_A), used, unused])
    sessions = {s.session_id: s for s in codex.list_sessions(home, cache, [])}
    assert set(sessions) == {ID_A, ID_B}
    assert sessions[ID_B].forked_from == ID_A
    assert sessions[ID_B].last_message == "Try another approach"
    assert sessions[ID_A].forked_from is None


def test_open_turn_is_active_even_when_detached(tmp_path, cache, live_pid):
    home = tmp_path / ".codex"
    make_codex_db(home, [_thread(home, "t1", turn_open=True)])
    make_codex_daemon(home, live_pid)
    [s] = codex.list_sessions(home, cache, processes=[])  # no terminal attached
    assert s.status == "active"
    assert s.last_message == "Refactor the module"
    assert s.last_message_role == "user"


def test_open_turn_with_dead_daemon_is_closed(tmp_path, cache):
    home = tmp_path / ".codex"
    make_codex_db(home, [_thread(home, "t1", turn_open=True)])
    make_codex_daemon(home, dead_pid())
    [s] = codex.list_sessions(home, cache, [])
    assert s.status == "closed"


def test_missing_rollout_falls_back_to_preview(tmp_path, cache):
    home = tmp_path / ".codex"
    t = _thread(home, "t1")
    t["rollout_path"] = str(home / "gone.jsonl")
    make_codex_db(home, [t])
    [s] = codex.list_sessions(home, cache, [])
    assert s.last_message == "Refactor the module"


def test_picks_newest_state_db(tmp_path):
    home = tmp_path / ".codex"
    home.mkdir()
    for name in ("state_4.sqlite", "state_12.sqlite", "state_5.sqlite", "state_x.sqlite"):
        (home / name).touch()
    assert codex.find_state_db(home).name == "state_12.sqlite"


def test_no_database_is_empty(tmp_path, cache):
    assert codex.list_sessions(tmp_path, cache, []) == []

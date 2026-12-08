import json

from conftest import claude_msg, dead_pid, write_jsonl

from switchboard.sources import claude


def _home(tmp_path):
    return tmp_path / ".claude"


def test_parses_title_last_message_and_skips_noise(tmp_path, cache):
    home = _home(tmp_path)
    write_jsonl(
        home / "projects" / "-work-alpha" / "s1.jsonl",
        [
            {"type": "permission-mode", "permissionMode": "default", "sessionId": "s1"},
            claude_msg("user", "<command-name>/plan</command-name>", "2026-01-01T10:00:00Z"),
            claude_msg("user", "Build the parser", "2026-01-01T10:00:01Z"),
            claude_msg(
                "assistant",
                [{"type": "thinking", "thinking": "..."}, {"type": "text", "text": "On it."}],
                "2026-01-01T10:00:05Z",
            ),
            claude_msg(
                "assistant",
                [{"type": "tool_use", "name": "Bash", "input": {}}],
                "2026-01-01T10:00:06Z",
            ),
            claude_msg("user", [{"type": "tool_result", "content": "ok"}], "2026-01-01T10:00:07Z"),
            claude_msg("assistant", "Sidechain chatter", "2026-01-01T10:00:08Z", isSidechain=True),
            {"type": "ai-title", "aiTitle": "Parser work", "sessionId": "s1"},
            {"type": "some-future-type", "whatever": True},
        ],
        trailing='{"type": "assistant", "trunc',  # half-written line
    )
    [s] = claude.list_sessions(home, cache)
    assert s.session_id == "s1"
    assert s.title == "Parser work"
    assert s.project_path == "/work/alpha"
    assert s.project_name == "alpha"
    assert s.last_message == "On it."
    assert s.last_message_role == "assistant"
    assert s.status == "closed"
    assert s.git_branch == "main"
    # Last activity includes the tool-result entry; sidechain entries are ignored.
    assert s.last_activity == claude.parse_iso("2026-01-01T10:00:07Z")
    assert len(s.activity) == 1 and s.activity[0][1] == s.last_activity


def test_live_session_status(tmp_path, cache, live_pid):
    home = _home(tmp_path)
    for sid in ("busy1", "idle1", "gone1"):
        write_jsonl(
            home / "projects" / "-work-beta" / f"{sid}.jsonl",
            [claude_msg("user", f"hello {sid}", "2026-01-01T10:00:00Z", cwd="/work/beta")],
        )
    sessions_dir = home / "sessions"
    sessions_dir.mkdir(parents=True)
    for sid, pid, status in (
        ("busy1", live_pid, "busy"),
        ("idle1", live_pid, "idle"),
        ("gone1", dead_pid(), "busy"),  # stale file left behind by a crashed process
    ):
        (sessions_dir / f"{sid}.json").write_text(
            json.dumps({"pid": pid, "sessionId": sid, "cwd": "/work/beta", "status": status})
        )
    got = {s.session_id: s.status for s in claude.list_sessions(home, cache)}
    assert got == {"busy1": "active", "idle1": "idle", "gone1": "closed"}


def test_live_session_without_transcript_is_listed(tmp_path, cache, live_pid):
    home = _home(tmp_path)
    (home / "sessions").mkdir(parents=True)
    (home / "sessions" / "1.json").write_text(
        json.dumps(
            {
                "pid": live_pid,
                "sessionId": "new1",
                "cwd": "/work/gamma",
                "status": "idle",
                "name": "fresh session",
            }
        )
    )
    [s] = claude.list_sessions(home, cache)
    assert (s.session_id, s.status, s.project_path, s.title) == (
        "new1",
        "idle",
        "/work/gamma",
        "fresh session",
    )


def test_subagents_and_empty_closed_sessions_are_not_listed(tmp_path, cache):
    home = _home(tmp_path)
    proj = home / "projects" / "-work-alpha"
    write_jsonl(proj / "main.jsonl", [claude_msg("user", "hi", "2026-01-01T10:00:00Z")])
    write_jsonl(
        proj / "main" / "subagents" / "agent-1.jsonl",
        [claude_msg("user", "sub", "2026-01-01T10:00:00Z")],
    )
    write_jsonl(proj / "empty.jsonl", [{"type": "mode", "mode": "normal"}])
    assert [s.session_id for s in claude.list_sessions(home, cache)] == ["main"]


def test_missing_home_is_empty(tmp_path, cache):
    assert claude.list_sessions(tmp_path / "nope", cache) == []

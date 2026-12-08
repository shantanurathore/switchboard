import sys

import pytest

from switchboard import launch
from switchboard.launch import LaunchError

SID = "01a24eff-d977-7490-94e0-44e9e7fdccc5"


@pytest.fixture
def fake_bins(tmp_path, monkeypatch):
    for tool in ("claude", "codex"):
        exe = tmp_path / f"fake-{tool}"
        exe.write_text("")
        exe.chmod(0o755)
        monkeypatch.setenv(f"SWITCHBOARD_{tool.upper()}_BIN", str(exe))
    return tmp_path


@pytest.mark.parametrize(
    ("tool", "mode", "expected"),
    [
        ("claude", "new", []),
        ("claude", "resume", ["--resume", SID]),
        ("claude", "fork", ["--resume", SID, "--fork-session"]),
        ("codex", "new", []),
        ("codex", "resume", ["resume", SID]),
        ("codex", "fork", ["fork", SID]),
    ],
)
def test_build_commands(fake_bins, tool, mode, expected):
    spec = launch.build(tool, mode, str(fake_bins), SID)
    assert spec.argv == [str(fake_bins / f"fake-{tool}"), *expected]
    assert spec.cwd == str(fake_bins)
    assert spec.session_id == (None if mode == "new" else SID)


@pytest.mark.parametrize(
    ("tool", "mode", "sid", "message"),
    [
        ("bash", "new", None, "Unknown tool"),
        ("claude", "exec", None, "Unknown mode"),
        ("claude", "resume", None, "valid session id"),
        ("claude", "resume", "abc; rm -rf /", "valid session id"),
        ("claude", "fork", "--dangerously-skip-permissions", "valid session id"),
    ],
)
def test_build_rejects_bad_input(fake_bins, tool, mode, sid, message):
    with pytest.raises(LaunchError, match=message):
        launch.build(tool, mode, str(fake_bins), sid)


def test_build_rejects_missing_folder(fake_bins):
    with pytest.raises(LaunchError, match="does not exist"):
        launch.build("claude", "new", str(fake_bins / "nope"))


def test_missing_executable_has_helpful_error(tmp_path, monkeypatch):
    monkeypatch.setenv("SWITCHBOARD_CLAUDE_BIN", str(tmp_path / "not-there"))
    with pytest.raises(LaunchError, match="SWITCHBOARD_CLAUDE_BIN"):
        launch.build("claude", "new", str(tmp_path))


@pytest.mark.skipif(sys.platform == "win32", reason="PATH lookup needs .exe/.cmd on Windows")
def test_find_executable_uses_path(tmp_path, monkeypatch):
    monkeypatch.delenv("SWITCHBOARD_CODEX_BIN", raising=False)
    exe = tmp_path / "codex"
    exe.write_text("")
    exe.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path))
    assert launch.find_executable("codex") == str(exe)


def test_child_env_strips_parent_claude_markers(monkeypatch):
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setenv("KEEP_ME", "yes")
    env = launch.child_env()
    assert "CLAUDECODE" not in env
    assert env["KEEP_ME"] == "yes"
    assert env["TERM"] == "xterm-256color"

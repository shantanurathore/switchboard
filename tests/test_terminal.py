"""Terminal manager on this OS's real PTY backend, driving a harmless Python script."""

import asyncio
import sys

from switchboard.launch import LaunchSpec
from switchboard.terminal import manager as manager_mod
from switchboard.terminal.manager import EXITED, TerminalManager

ECHO_SCRIPT = """
import sys
print("ready", flush=True)
for line in sys.stdin:
    line = line.strip()
    if line == "quit":
        sys.exit(3)
    print("got:" + line, flush=True)
"""


def _spec(tmp_path, script=ECHO_SCRIPT):
    return LaunchSpec("claude", "new", [sys.executable, "-c", script], str(tmp_path), None)


async def _read_until(queue, needle, timeout=10.0):
    buf = b""

    async def go():
        nonlocal buf
        while needle.encode() not in buf:
            item = await queue.get()
            if item is EXITED:
                return True
            buf += item
        return False

    exited = await asyncio.wait_for(go(), timeout)
    return buf.decode(errors="replace"), exited


def test_spawn_echo_and_exit(tmp_path):
    async def scenario():
        m = TerminalManager()
        term = m.start(_spec(tmp_path))
        _, queue = m.attach(term)
        out, _ = await _read_until(queue, "ready")
        assert "ready" in out

        m.write(term, b"hello\r")
        out, _ = await _read_until(queue, "got:hello")
        assert "got:hello" in out

        m.write(term, b"quit\r")
        while (await asyncio.wait_for(queue.get(), 10)) is not EXITED:
            pass
        assert term.exited
        assert term.exit_code == 3

        # A browser connecting later still gets the history.
        backlog, _ = m.attach(term)
        assert b"got:hello" in backlog
        m.close_all()

    asyncio.run(scenario())


def test_close_terminates_running_process(tmp_path):
    async def scenario():
        m = TerminalManager()
        term = m.start(_spec(tmp_path, "import time\nprint('up', flush=True)\ntime.sleep(60)"))
        _, queue = m.attach(term)
        await _read_until(queue, "up")
        assert m.close(term.id)
        assert m.get(term.id) is None
        for _ in range(100):
            if not term.pty.is_alive():
                break
            await asyncio.sleep(0.05)
        assert not term.pty.is_alive()

    asyncio.run(scenario())


def test_scrollback_is_capped(monkeypatch):
    monkeypatch.setattr(manager_mod, "SCROLLBACK_BYTES", 10)

    class FakePty:
        pid = 1

    term = manager_mod.Terminal(id="t", spec=None, pty=FakePty(), created_at=0)
    m = TerminalManager()
    m._publish(term, b"0123456789")
    m._publish(term, b"abc")
    assert bytes(term.scrollback) == b"3456789abc"

"""Terminal API: security checks and the resume/fork rules. Uses a fake `claude` script."""

import json
import os
import sys

import pytest
from conftest import claude_msg, write_jsonl
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from switchboard.api import create_app
from switchboard.cache import ParseCache
from switchboard.store import SessionStore

pytestmark = pytest.mark.skipif(
    sys.platform == "win32", reason="fake CLI is a POSIX script; Windows variant still to do"
)

TOKEN = "test-token"
ORIGIN = {"origin": "http://testserver"}
AUTH = {"x-switchboard-token": TOKEN, **ORIGIN}
CLOSED_SID = "11111111-1111-4111-8111-111111111111"
OPEN_SID = "22222222-2222-4222-8222-222222222222"

# `#!/usr/bin/env python3`, not sys.executable: shebangs can't hold paths with spaces
# (the venv may live under a folder like "Multi Agent Dashboard").
FAKE_CLI = """#!/usr/bin/env python3
import sys
print("FAKE " + " ".join(sys.argv[1:]), flush=True)
for line in sys.stdin:
    print("echo:" + line.strip(), flush=True)
"""


@pytest.fixture
def client(tmp_path, monkeypatch):
    fake = tmp_path / "fake-claude"
    fake.write_text(FAKE_CLI)
    fake.chmod(0o755)
    monkeypatch.setenv("SWITCHBOARD_CLAUDE_BIN", str(fake))

    project = tmp_path / "proj"
    project.mkdir()
    home = tmp_path / ".claude"
    for sid in (CLOSED_SID, OPEN_SID):
        write_jsonl(
            home / "projects" / "-proj" / f"{sid}.jsonl",
            [claude_msg("user", "hello", "2026-01-01T10:00:00Z", cwd=str(project))],
        )
    (home / "sessions").mkdir()
    (home / "sessions" / "1.json").write_text(
        json.dumps({"pid": os.getpid(), "sessionId": OPEN_SID, "status": "idle"})
    )

    store = SessionStore(home, tmp_path / ".codex", ParseCache(), codex_processes=list)
    store.refresh()
    app = create_app(store, background=False, token=TOKEN)
    with TestClient(app) as c:
        c.project = project
        yield c


def _read_ws(ws, needle, limit=50):
    out = ""
    for _ in range(limit):
        msg = ws.receive()
        if msg.get("bytes"):
            out += msg["bytes"].decode(errors="replace")
        if needle in out:
            return out
    raise AssertionError(f"{needle!r} not seen in {out!r}")


def test_page_embeds_token(client):
    html = client.get("/").text
    assert TOKEN in html
    assert "__SWITCHBOARD_TOKEN__" not in html


@pytest.mark.parametrize(
    "headers",
    [
        {},  # no token
        {"x-switchboard-token": "wrong", **ORIGIN},
        {"x-switchboard-token": TOKEN, "origin": "https://evil.example"},
    ],
)
def test_create_requires_token_and_same_origin(client, headers):
    r = client.post(
        "/api/terminals",
        json={"tool": "claude", "mode": "new", "project_path": str(client.project)},
        headers=headers,
    )
    assert r.status_code == 403


@pytest.mark.parametrize(
    "url_headers",
    [
        ("?token=wrong", ORIGIN),
        ("", ORIGIN),
        (f"?token={TOKEN}", {"origin": "https://evil.example"}),
    ],
)
def test_websocket_requires_token_and_same_origin(client, url_headers):
    r = client.post(
        "/api/terminals",
        json={"tool": "claude", "mode": "new", "project_path": str(client.project)},
        headers=AUTH,
    )
    term_id = r.json()["terminal"]["id"]
    query, headers = url_headers
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/api/terminals/{term_id}/ws{query}", headers=headers):
            pass


def test_new_session_round_trip(client):
    r = client.post(
        "/api/terminals",
        json={"tool": "claude", "mode": "new", "project_path": str(client.project)},
        headers=AUTH,
    )
    assert r.status_code == 200
    term = r.json()["terminal"]
    with client.websocket_connect(
        f"/api/terminals/{term['id']}/ws?token={TOKEN}", headers=ORIGIN
    ) as ws:
        assert "FAKE" in _read_ws(ws, "FAKE")
        ws.send_text(json.dumps({"type": "resize", "rows": 40, "cols": 120}))
        ws.send_text(json.dumps({"type": "input", "data": "ping\r"}))
        assert "echo:ping" in _read_ws(ws, "echo:ping")

    assert [t["id"] for t in client.get("/api/terminals").json()] == [term["id"]]
    assert client.delete(f"/api/terminals/{term['id']}", headers=AUTH).status_code == 200
    assert client.get("/api/terminals").json() == []


def test_resume_closed_session_uses_session_folder_and_reuses_terminal(client):
    body = {"tool": "claude", "mode": "resume", "session_id": CLOSED_SID, "project_path": "/etc"}
    first = client.post("/api/terminals", json=body, headers=AUTH).json()
    assert first["reused"] is False
    assert first["terminal"]["project_path"] == str(client.project)  # not the client's "/etc"
    with client.websocket_connect(
        f"/api/terminals/{first['terminal']['id']}/ws?token={TOKEN}", headers=ORIGIN
    ) as ws:
        assert f"FAKE --resume {CLOSED_SID}" in _read_ws(ws, CLOSED_SID)

    second = client.post("/api/terminals", json=body, headers=AUTH).json()
    assert second["reused"] is True
    assert second["terminal"]["id"] == first["terminal"]["id"]


def test_resume_open_session_is_blocked_but_fork_works(client):
    body = {"tool": "claude", "mode": "resume", "session_id": OPEN_SID}
    r = client.post("/api/terminals", json=body, headers=AUTH)
    assert r.status_code == 409
    assert "Fork" in r.json()["detail"]["message"]

    r = client.post("/api/terminals", json={**body, "mode": "fork"}, headers=AUTH)
    assert r.status_code == 200
    fork = r.json()["terminal"]
    # The fork is a different session: it must not be linked to the original's card.
    assert fork["session_id"] != OPEN_SID
    assert fork["source_session_id"] == OPEN_SID


def test_unknown_session_and_bad_folder(client):
    r = client.post(
        "/api/terminals",
        json={
            "tool": "claude",
            "mode": "resume",
            "session_id": "33333333-3333-4333-8333-333333333333",
        },
        headers=AUTH,
    )
    assert r.status_code == 404
    r = client.post(
        "/api/terminals",
        json={"tool": "claude", "mode": "new", "project_path": "/definitely/not/here"},
        headers=AUTH,
    )
    assert r.status_code == 400

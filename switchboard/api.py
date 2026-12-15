"""FastAPI app: session list, change stream, terminals, and the static dashboard.

Security model (the server can start programs, so this matters):
  * Bound to 127.0.0.1 only (see __main__).
  * Host header allowlist: blocks DNS rebinding, where a web page points its own domain
    at 127.0.0.1 to talk to local servers.
  * A random token per server run, embedded in the dashboard page. It is required for
    every request that starts/stops anything, and for terminal WebSockets. Other sites
    can't read the page (same-origin policy), so they can't learn the token.
  * Origin check on those requests too. Browsers don't apply CORS to WebSockets, so
    without it any website could open ws://127.0.0.1:... in the user's browser.
  * Anti-framing headers on every response: no other site may show the dashboard in an
    iframe, which blocks clickjacking (tricking the user into clicking or typing into it).
  * No CORS headers are ever sent, so other sites can't read any API response.
Full write-up: SECURITY.md.
"""

from __future__ import annotations

import asyncio
import json
import logging
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.datastructures import MutableHeaders
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from . import briefing, context, launch, platform
from .launch import LaunchError
from .store import SessionStore
from .terminal.manager import EXITED, TerminalManager

log = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).parent / "static"
ALLOWED_HOSTS = ["127.0.0.1", "localhost", "testserver"]
TOKEN_HEADER = "x-switchboard-token"
TOKEN_PLACEHOLDER = "__SWITCHBOARD_TOKEN__"
SECURITY_HEADERS = {
    "Content-Security-Policy": "frame-ancestors 'none'",
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    # Not security: make browsers re-check page files on every load (cheap, thanks to ETags),
    # so an updated Switchboard never runs a stale cached app.js against a newer page.
    "Cache-Control": "no-cache",
}


class SecurityHeadersMiddleware:
    """Adds SECURITY_HEADERS to every HTTP response (plain ASGI, so SSE streaming is untouched)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in SECURITY_HEADERS.items():
                    headers.setdefault(name, value)
            await send(message)

        await self.app(scope, receive, send_with_headers)


class TerminalRequest(BaseModel):
    tool: str
    mode: str = "resume"
    session_id: str | None = None
    project_path: str | None = None
    rows: int = Field(30, ge=5, le=500)
    cols: int = Field(100, ge=20, le=500)


class FolderRequest(BaseModel):
    project: str


def _origin_ok(origin: str | None, host: str | None) -> bool:
    """A browser request must come from the dashboard page itself.
    Non-browser clients send no Origin; they still need the token."""
    return origin is None or (host is not None and origin == f"http://{host}")


def create_app(
    store: SessionStore,
    manager: TerminalManager | None = None,
    background: bool = True,
    token: str | None = None,
) -> FastAPI:
    manager = manager or TerminalManager()
    token = token or secrets.token_urlsafe(32)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        observer = None
        if background:
            from .watcher import start_watcher

            store.start()
            observer = start_watcher(store)
        try:
            yield
        finally:
            manager.close_all()
            if observer is not None:
                observer.stop()
                observer.join(timeout=5)
            if background:
                store.stop()

    app = FastAPI(title="Switchboard", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)
    app.add_middleware(SecurityHeadersMiddleware)  # outermost, so even rejections get them
    app.state.token = token
    app.state.manager = manager

    def require_auth(request: Request) -> None:
        supplied = request.headers.get(TOKEN_HEADER, "")
        if not secrets.compare_digest(supplied, token):
            raise HTTPException(403, "Missing or invalid token")
        if not _origin_ok(request.headers.get("origin"), request.headers.get("host")):
            raise HTTPException(403, "Cross-origin request refused")

    # ----- page -----

    @app.get("/", include_in_schema=False)
    def index() -> HTMLResponse:
        html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
        return HTMLResponse(
            html.replace(TOKEN_PLACEHOLDER, token), headers={"Cache-Control": "no-store"}
        )

    # ----- sessions -----

    @app.get("/api/sessions")
    def sessions() -> dict:
        return store.snapshot()

    @app.get("/api/events")
    async def events(request: Request) -> StreamingResponse:
        async def stream() -> AsyncIterator[str]:
            last, idle_ticks = None, 0
            while not await request.is_disconnected():
                if store.version != last:
                    last, idle_ticks = store.version, 0
                    yield f"event: changed\ndata: {last}\n\n"
                elif idle_ticks >= 15:
                    idle_ticks = 0
                    yield ": keep-alive\n\n"
                idle_ticks += 1
                await asyncio.sleep(1)

        return StreamingResponse(
            stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"}
        )

    # ----- project context (read-only notes such as progress.md) -----

    def known_projects() -> set[str]:
        return {s["project_path"] for s in store.snapshot()["sessions"] if s.get("project_path")}

    @app.get("/api/context")
    def context_index() -> dict:
        """Which context files each known project has (for the panel buttons)."""
        out = {}
        for path in known_projects():
            files = context.list_files(Path(path))
            if files:
                out[path] = files
        return {"projects": out}

    @app.get("/api/briefing", dependencies=[Depends(require_auth)])
    def briefing_view() -> dict:
        """Per known project: the latest progress.md session, open items, and git state."""
        return briefing.briefing(known_projects())

    @app.get("/api/context/file", dependencies=[Depends(require_auth)])
    def context_file(project: str, name: str) -> dict:
        """One rendered file: only a known project folder and a name on CONTEXT_FILES."""
        if project not in known_projects():
            raise HTTPException(404, "Unknown project")
        try:
            return context.read_file(Path(project), name)
        except context.ContextError as exc:
            raise HTTPException(400, str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(404, "File not found") from exc

    @app.post("/api/open-folder", dependencies=[Depends(require_auth)])
    def open_folder(req: FolderRequest) -> dict:
        """Show a known project folder in the file manager. Only folders where a session ran."""
        if req.project not in known_projects():
            raise HTTPException(404, "Unknown project")
        folder = Path(req.project)
        if not folder.is_dir():
            raise HTTPException(404, "Folder no longer exists")
        try:
            platform.open_folder(folder)
        except OSError as exc:
            raise HTTPException(500, f"Could not open the folder: {exc}") from exc
        return {"ok": True}

    @app.get("/api/tools")
    def tools() -> dict:
        return {tool: launch.find_executable(tool) is not None for tool in launch.TOOLS}

    # ----- terminals -----

    def terminal_info(term) -> dict[str, Any]:
        info = term.info()
        if info["session_id"] is None:
            # A new session gets its id once the CLI writes it; match on the process id.
            match = next(
                (s for s in store.snapshot()["sessions"] if s.get("pid") == info["pid"]), None
            )
            info["session_id"] = match["session_id"] if match else None
        return info

    @app.get("/api/terminals")
    def list_terminals() -> list[dict]:
        return [terminal_info(t) for t in manager.list()]

    @app.post("/api/terminals", dependencies=[Depends(require_auth)])
    async def create_terminal(req: TerminalRequest) -> dict:
        cwd = req.project_path
        if req.mode in ("resume", "fork"):
            session = store.find(req.tool, req.session_id or "")
            if session is None:
                raise HTTPException(404, "Session not found")
            cwd = session["project_path"]  # never trust a client-supplied path here
            if req.mode == "resume":
                existing = manager.find_running(req.tool, session["session_id"])
                if existing is not None:
                    return {"terminal": terminal_info(existing), "reused": True}
                if session["status"] != "closed":
                    raise HTTPException(
                        409,
                        {
                            "message": "This session is already open in another terminal. "
                            "Fork it to continue in a new session instead.",
                            "pid": session.get("pid"),
                        },
                    )
        try:
            spec = launch.build(req.tool, req.mode, cwd or "", req.session_id)
        except LaunchError as exc:
            raise HTTPException(400, str(exc)) from exc
        try:
            term = manager.start(spec, rows=req.rows, cols=req.cols)
        except OSError as exc:
            log.exception("Could not start %s", spec.argv)
            raise HTTPException(500, f"Could not start {req.tool}: {exc}") from exc
        store.wake()
        return {"terminal": terminal_info(term), "reused": False}

    @app.delete("/api/terminals/{term_id}", dependencies=[Depends(require_auth)])
    def close_terminal(term_id: str) -> dict:
        if not manager.close(term_id):
            raise HTTPException(404, "No such terminal")
        store.wake()
        return {"closed": term_id}

    @app.websocket("/api/terminals/{term_id}/ws")
    async def terminal_ws(websocket: WebSocket, term_id: str) -> None:
        supplied = websocket.query_params.get("token", "")
        if not secrets.compare_digest(supplied, token) or not _origin_ok(
            websocket.headers.get("origin"), websocket.headers.get("host")
        ):
            await websocket.close(code=1008)  # before accept: the handshake gets a 403
            return
        term = manager.get(term_id)
        if term is None:
            await websocket.close(code=4404)
            return

        await websocket.accept()
        backlog, queue = manager.attach(term)
        try:
            if backlog:
                await websocket.send_bytes(backlog)
            if term.exited:
                await websocket.send_text(json.dumps({"type": "exit", "code": term.exit_code}))

            async def pump_output() -> None:
                while True:
                    data = await queue.get()
                    if data is EXITED:
                        await websocket.send_text(
                            json.dumps({"type": "exit", "code": term.exit_code})
                        )
                        continue  # keep the socket open so the user can read the final output
                    await websocket.send_bytes(data)

            async def pump_input() -> None:
                while True:
                    msg = json.loads(await websocket.receive_text())
                    if msg.get("type") == "input" and isinstance(msg.get("data"), str):
                        await asyncio.to_thread(manager.write, term, msg["data"].encode("utf-8"))
                    elif msg.get("type") == "resize":
                        manager.resize(term, int(msg.get("rows", 0)), int(msg.get("cols", 0)))

            tasks = [asyncio.create_task(pump_output()), asyncio.create_task(pump_input())]
            done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in pending:
                task.cancel()
            for task in done:
                with suppress(WebSocketDisconnect, json.JSONDecodeError, ValueError):
                    task.result()
        except WebSocketDisconnect:
            pass
        finally:
            manager.detach(term, queue)

    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
    return app

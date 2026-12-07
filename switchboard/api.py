"""FastAPI app: JSON session list, a change stream, and the static dashboard."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .store import SessionStore

STATIC_DIR = Path(__file__).parent / "static"

# Only answer requests addressed to this machine. Blocks DNS-rebinding attacks, where a
# web page points its own domain at 127.0.0.1 to read local servers.
ALLOWED_HOSTS = ["127.0.0.1", "localhost", "testserver"]


def create_app(store: SessionStore, background: bool = True) -> FastAPI:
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
            if observer is not None:
                observer.stop()
                observer.join(timeout=5)
            if background:
                store.stop()

    app = FastAPI(title="Switchboard", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)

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

    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
    return app

"""FastAPI application entrypoint with shared WAL SQLite init & live SSE watcher."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.config import get_settings
from app.db.database import init_db_sync
from app.logging_config import configure_logging
from app.services.event_bus import SQLiteEventBroadcaster


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings.log_level)
    db_path = settings.resolved_db_path()
    init_db_sync(db_path)

    broadcaster = SQLiteEventBroadcaster(
        db_path=db_path,
        poll_interval_sec=settings.sse_poll_interval_sec,
    )
    app.state.broadcaster = broadcaster
    await broadcaster.start()
    try:
        yield
    finally:
        await broadcaster.stop()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="YouTube Channel Topic Analytics API",
        version="0.1.0",
        description="Zero-API-Key MCP-First analytics backend reading shared WAL SQLite.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(api_router)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "mode": "mcp_first"}

    return app


app = create_app()

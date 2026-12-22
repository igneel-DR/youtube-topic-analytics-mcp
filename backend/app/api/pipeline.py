"""Pipeline status, recent event logs, and cross-process WAL-backed SSE stream."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from app.api.deps import get_broadcaster, get_db_path
from app.db.database import get_sync_connection
from app.db.repositories import get_pipeline_status_snapshot
from app.schemas.api import PipelineEventDTO
from app.services.event_bus import SQLiteEventBroadcaster

router = APIRouter(prefix="/pipeline", tags=["pipeline"])


@router.get("/status")
def pipeline_status(
    channel_id: str | None = Query(default=None),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    with get_sync_connection(db_path) as conn:
        return get_pipeline_status_snapshot(conn, channel_id=channel_id).model_dump()


@router.get("/logs", response_model=list[PipelineEventDTO])
def pipeline_logs(
    channel_id: str | None = Query(default=None),
    limit: int = Query(default=40, ge=1, le=200),
    db_path: Path = Depends(get_db_path),
) -> list[PipelineEventDTO]:
    with get_sync_connection(db_path) as conn:
        if channel_id:
            rows = conn.execute(
                """
                SELECT id, channel_id, level, event_type, message, created_at
                FROM pipeline_events
                WHERE channel_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (channel_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, channel_id, level, event_type, message, created_at
                FROM pipeline_events
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
    return [
        PipelineEventDTO(
            id=int(r["id"]),
            channel_id=r["channel_id"],
            level=str(r["level"]),
            event_type=str(r["event_type"]),
            message=str(r["message"]),
            created_at=str(r["created_at"]),
        )
        for r in rows
    ]


@router.get("/events")
async def stream_events(
    channel_id: str | None = Query(default=None),
    broadcaster: SQLiteEventBroadcaster = Depends(get_broadcaster),
) -> StreamingResponse:
    """Server-Sent Events stream pushed whenever MCP Server or API updates SQLite."""
    return StreamingResponse(
        broadcaster.stream(channel_id=channel_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )

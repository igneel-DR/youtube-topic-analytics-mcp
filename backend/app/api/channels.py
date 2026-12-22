"""Channel listing, selection, ingestion trigger, and video checkpoint endpoints."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException

from app.api.deps import get_app_settings, get_db_path
from app.config import Settings
from app.db.database import get_sync_connection
from app.schemas.api import ChannelIngestRequest, ChannelSummaryDTO
from app.services.ingestion import ingest_youtube_channel

router = APIRouter(prefix="/channels", tags=["channels"])


@router.get("", response_model=list[ChannelSummaryDTO])
def list_channels(db_path: Path = Depends(get_db_path)) -> list[ChannelSummaryDTO]:
    with get_sync_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM channels ORDER BY is_active DESC, updated_at DESC"
        ).fetchall()
    return [
        ChannelSummaryDTO(
            id=str(r["id"]),
            url=str(r["url"]),
            name=r["name"],
            handle=r["handle"],
            is_active=bool(r["is_active"]),
            pipeline_status=str(r["pipeline_status"]),
            active_taxonomy_id=r["active_taxonomy_id"],
            total_videos_found=int(r["total_videos_found"]),
            last_error=r["last_error"],
            created_at=str(r["created_at"]),
            updated_at=str(r["updated_at"]),
        )
        for r in rows
    ]


@router.post("/ingest")
async def trigger_ingest(
    payload: ChannelIngestRequest,
    background_tasks: BackgroundTasks,
    settings: Settings = Depends(get_app_settings),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    """Kick off yt-dlp ingestion in a background thread (mirrors MCP ingest_channel)."""
    def _run() -> None:
        ingest_youtube_channel(
            channel_url=payload.channel_url,
            settings=settings,
            db_path=db_path,
            max_videos=payload.max_videos,
        )

    background_tasks.add_task(asyncio.to_thread, _run)
    return {
        "status": "started",
        "channel_url": payload.channel_url,
        "message": "Channel ingestion started in background. Live progress will stream over SSE.",
    }


@router.post("/{channel_id}/activate")
def activate_channel(channel_id: str, db_path: Path = Depends(get_db_path)) -> dict[str, Any]:
    with get_sync_connection(db_path) as conn:
        row = conn.execute("SELECT id FROM channels WHERE id = ?", (channel_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Channel not found.")
        conn.execute("UPDATE channels SET is_active = 0 WHERE id != ?", (channel_id,))
        conn.execute(
            "UPDATE channels SET is_active = 1, updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE id = ?",
            (channel_id,),
        )
        conn.commit()
    return {"active_channel_id": channel_id}


@router.get("/{channel_id}/videos")
def list_channel_videos(
    channel_id: str,
    status: str | None = None,
    limit: int = 100,
    db_path: Path = Depends(get_db_path),
) -> list[dict[str, Any]]:
    safe_limit = max(1, min(limit, 500))
    with get_sync_connection(db_path) as conn:
        if status:
            rows = conn.execute(
                """
                SELECT id, title, url, published_at, duration_sec, detected_language,
                       transcript_source, status, error_message, updated_at
                FROM videos
                WHERE channel_id = ? AND status = ?
                ORDER BY published_at DESC
                LIMIT ?
                """,
                (channel_id, status, safe_limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, title, url, published_at, duration_sec, detected_language,
                       transcript_source, status, error_message, updated_at
                FROM videos
                WHERE channel_id = ?
                ORDER BY published_at DESC
                LIMIT ?
                """,
                (channel_id, safe_limit),
            ).fetchall()
    return [dict(r) for r in rows]

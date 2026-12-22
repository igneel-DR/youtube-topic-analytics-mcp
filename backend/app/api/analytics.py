"""Time-weighted analytics, sub-topic drill-down, timeline, and evidence explorer API."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_db_path
from app.db.database import get_sync_connection
from app.schemas.api import (
    EvidencePageDTO,
    OverviewAnalyticsDTO,
    SubTopicItem,
    TimelinePointDTO,
)
from app.services.aggregator import (
    get_overview_analytics,
    get_subtopic_breakdown,
    get_topic_timeline,
    search_evidence_segments,
)

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/overview", response_model=OverviewAnalyticsDTO)
def analytics_overview(
    channel_id: str | None = Query(default=None),
    db_path: Path = Depends(get_db_path),
) -> OverviewAnalyticsDTO:
    with get_sync_connection(db_path) as conn:
        return get_overview_analytics(conn, channel_id=channel_id)


@router.get("/topics/{topic_key}/subtopics", response_model=list[SubTopicItem])
def topic_subtopics(
    topic_key: str,
    channel_id: str | None = Query(default=None),
    db_path: Path = Depends(get_db_path),
) -> list[SubTopicItem]:
    with get_sync_connection(db_path) as conn:
        return get_subtopic_breakdown(conn, topic_key=topic_key, channel_id=channel_id)


@router.get("/timeline", response_model=list[TimelinePointDTO])
def analytics_timeline(
    granularity: Literal["month", "year"] = Query(default="month"),
    channel_id: str | None = Query(default=None),
    db_path: Path = Depends(get_db_path),
) -> list[TimelinePointDTO]:
    with get_sync_connection(db_path) as conn:
        return get_topic_timeline(conn, granularity=granularity, channel_id=channel_id)


@router.get("/evidence", response_model=EvidencePageDTO)
def analytics_evidence(
    channel_id: str | None = Query(default=None),
    topic_key: str | None = Query(default=None),
    sub_topic: str | None = Query(default=None),
    q: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db_path: Path = Depends(get_db_path),
) -> EvidencePageDTO:
    with get_sync_connection(db_path) as conn:
        return search_evidence_segments(
            conn,
            channel_id=channel_id,
            topic_key=topic_key,
            sub_topic=sub_topic,
            query=q,
            page=page,
            page_size=page_size,
        )

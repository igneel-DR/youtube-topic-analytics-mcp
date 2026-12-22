"""REST API request/response DTOs for FastAPI endpoints."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.mcp_tools import TaxonomyCategory


class ChannelIngestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    channel_url: str = Field(..., min_length=8, max_length=500)
    max_videos: int | None = Field(default=None, ge=1, le=2000)


class ChannelSummaryDTO(BaseModel):
    id: str
    url: str
    name: str | None
    handle: str | None
    is_active: bool
    pipeline_status: str
    active_taxonomy_id: int | None
    total_videos_found: int
    last_error: str | None
    created_at: str
    updated_at: str


class TaxonomyUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    categories: list[TaxonomyCategory] = Field(..., min_length=2, max_length=25)
    notes: str = Field(default="", max_length=600)
    lock: bool = True


class TaxonomyMergeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    source_topic_key: str
    target_topic_key: str


class TopicDistributionItem(BaseModel):
    topic_key: str
    display_name: str
    color_hex: str
    duration_sec: float
    duration_hours: float
    percentage: float
    chunk_count: int
    video_count: int
    avg_confidence: float


class SubTopicItem(BaseModel):
    sub_topic: str
    duration_sec: float
    duration_hours: float
    percentage_of_topic: float
    percentage_of_channel: float
    chunk_count: int


class OverviewAnalyticsDTO(BaseModel):
    channel_id: str
    total_videos_found: int
    total_videos_analyzed: int
    total_chunks_analyzed: int
    total_duration_sec: float
    total_hours_processed: float
    dominant_topic: TopicDistributionItem | None
    topic_diversity_score: float  # Normalized Shannon entropy in [0, 100]
    distribution: list[TopicDistributionItem]


class TimelinePointDTO(BaseModel):
    period: str  # YYYY-MM or YYYY
    total_duration_sec: float
    topics: dict[str, float]  # topic_key -> percentage in [0, 100]
    topic_hours: dict[str, float]  # topic_key -> hours


class EvidenceItemDTO(BaseModel):
    chunk_id: int
    video_id: str
    video_title: str
    published_at: str | None
    start_sec: float
    end_sec: float
    duration_sec: float
    master_topic_key: str
    master_topic_name: str
    topic_color: str
    sub_topic: str
    confidence: float
    rationale: str | None
    summary: str | None
    youtube_url: str
    excerpt: str


class EvidencePageDTO(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[EvidenceItemDTO]


class PipelineEventDTO(BaseModel):
    id: int
    channel_id: str | None
    level: str
    event_type: str
    message: str
    created_at: str
    extra: dict[str, Any] = Field(default_factory=dict)

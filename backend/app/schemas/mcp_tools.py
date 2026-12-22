"""Strict Pydantic v2 schemas for the FastMCP tool layer and optional LLM adapters."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, create_model, field_validator


class Pass1Result(BaseModel):
    """Single chunk open topic extraction result produced in Pass 1."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    chunk_id: int = Field(..., gt=0, description="Exact chunk_id from get_next_pass1_batch.")
    raw_topic: str = Field(
        ...,
        min_length=2,
        max_length=120,
        description="Concise English label for the primary topic discussed in this segment.",
    )
    sub_topics: list[str] = Field(
        default_factory=list,
        max_length=8,
        description="2–5 specific sub-topics, concepts, or entities discussed.",
    )
    summary: str = Field(
        ...,
        min_length=10,
        max_length=600,
        description="Objective 1–2 sentence English summary of the segment.",
    )

    @field_validator("sub_topics")
    @classmethod
    def deduplicate_sub_topics(cls, items: list[str]) -> list[str]:
        seen: set[str] = set()
        out: list[str] = []
        for s in items:
            cleaned = s.strip()
            if cleaned and cleaned.lower() not in seen:
                seen.add(cleaned.lower())
                out.append(cleaned)
        return out


class Pass1BatchItem(BaseModel):
    """Compact chunk payload returned by get_next_pass1_batch."""

    chunk_id: int
    video_title: str
    duration_sec: float
    transcript_text: str


class TaxonomyCategory(BaseModel):
    """One mutually exclusive Master Topic in the standardized taxonomy."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    topic_key: str = Field(
        ...,
        pattern=r"^[a-z0-9]+(?:_[a-z0-9]+)*$",
        min_length=2,
        max_length=60,
        description="Unique lowercase snake_case enum key enforced strictly in Pass 2.",
    )
    display_name: str = Field(..., min_length=2, max_length=80)
    description: str = Field(..., min_length=10, max_length=500)
    inclusion_criteria: str = Field(..., min_length=10, max_length=600)
    exclusion_criteria: str = Field(default="", max_length=400)
    sub_topics: list[str] = Field(..., min_length=1, max_length=15)
    raw_topic_aliases: list[str] = Field(
        default_factory=list,
        description="Pass 1 raw_topic labels merged into this Master Topic.",
    )
    color_hex: str | None = Field(
        default=None,
        pattern=r"^#[0-9a-fA-F]{6}$",
        description="Optional hex color for dashboard charts.",
    )


class MasterTaxonomy(BaseModel):
    """Complete standardized Master Taxonomy submitted in the Reduce phase."""

    model_config = ConfigDict(extra="forbid")

    categories: list[TaxonomyCategory] = Field(
        ...,
        min_length=2,
        max_length=25,
        description="Mutually exclusive Master Topics covering the entire channel (target 10–20).",
    )
    notes: str = Field(default="", max_length=600)
    lock: bool = Field(
        default=True,
        description="When true, locks the taxonomy immediately so Pass 2 can begin.",
    )

    @field_validator("categories")
    @classmethod
    def ensure_unique_keys(cls, cats: list[TaxonomyCategory]) -> list[TaxonomyCategory]:
        keys = [c.topic_key for c in cats]
        if len(keys) != len(set(keys)):
            raise ValueError("Duplicate topic_key entries detected in MasterTaxonomy.")
        return cats


class Pass2Result(BaseModel):
    """Strict chunk classification validated against locked Master Taxonomy keys."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    chunk_id: int = Field(..., gt=0, description="Exact chunk_id from get_next_pass2_batch.")
    master_topic: str = Field(
        ...,
        min_length=2,
        max_length=60,
        description="MUST match an exact topic_key from the locked Master Taxonomy.",
    )
    sub_topic: str = Field(..., min_length=2, max_length=120)
    confidence: float = Field(..., ge=0.0, le=1.0)
    rationale: str | None = Field(default=None, max_length=240)


class Pass2BatchItem(BaseModel):
    """Compact chunk payload returned by get_next_pass2_batch."""

    chunk_id: int
    video_title: str
    duration_sec: float
    transcript_text: str


class Pass2BatchResponse(BaseModel):
    """Batch response including locked taxonomy keys once at the top level."""

    taxonomy_id: int
    allowed_topics: list[dict[str, Any]]
    remaining_chunks: int
    chunks: list[Pass2BatchItem]


class PipelineStatusResponse(BaseModel):
    """Exact pipeline state counts returned by get_pipeline_status."""

    channel_id: str | None
    channel_name: str | None
    channel_url: str | None
    pipeline_status: str
    videos: dict[str, int]
    chunks: dict[str, int]
    taxonomy_status: str
    taxonomy_topic_count: int
    next_recommended_action: str


class BatchSaveReceipt(BaseModel):
    """Idempotent save result summary with per-item rejection diagnostics."""

    saved_count: int
    rejected_count: int = 0
    errors: list[dict[str, Any]] = Field(default_factory=list)
    remaining_in_stage: int


def build_pass2_enum_model(allowed_topic_keys: list[str]) -> type[BaseModel]:
    """Build a dynamic Enum-locked Pydantic model for optional direct-API Pass 2."""
    if not allowed_topic_keys:
        raise ValueError("Cannot build Pass 2 Enum schema with empty taxonomy keys.")

    topic_enum = Enum("MasterTopicEnum", {k: k for k in allowed_topic_keys}, type=str)
    return create_model(
        "Pass2EnumOutput",
        __config__=ConfigDict(extra="forbid", str_strip_whitespace=True),
        master_topic=(topic_enum, Field(..., description="Locked Master Taxonomy topic_key.")),
        sub_topic=(str, Field(..., min_length=2, max_length=120)),
        confidence=(float, Field(..., ge=0.0, le=1.0)),
        rationale=(str | None, Field(default=None, max_length=240)),
    )

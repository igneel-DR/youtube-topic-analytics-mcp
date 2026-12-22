"""Master Taxonomy inspection, editing, merging, and locking endpoints."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import get_db_path
from app.db.database import get_sync_connection
from app.db.repositories import resolve_channel_id
from app.schemas.api import TaxonomyMergeRequest, TaxonomyUpdateRequest
from app.schemas.mcp_tools import MasterTaxonomy
from app.services.taxonomy import (
    get_active_taxonomy,
    get_raw_topic_rollup,
    merge_taxonomy_topics,
    save_master_taxonomy,
)

router = APIRouter(prefix="/taxonomy", tags=["taxonomy"])


@router.get("")
def get_taxonomy(
    channel_id: str | None = Query(default=None),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    with get_sync_connection(db_path) as conn:
        tax = get_active_taxonomy(conn, channel_id=channel_id, require_locked=False)
        if not tax:
            return {"taxonomy_id": None, "status": "none", "categories": []}
        return tax


@router.get("/raw-topics")
def raw_topics(
    channel_id: str | None = Query(default=None),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    with get_sync_connection(db_path) as conn:
        return get_raw_topic_rollup(conn, channel_id=channel_id)


@router.put("")
def update_taxonomy(
    payload: TaxonomyUpdateRequest,
    channel_id: str | None = Query(default=None),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    taxonomy = MasterTaxonomy(
        categories=payload.categories,
        notes=payload.notes,
        lock=payload.lock,
    )
    with get_sync_connection(db_path) as conn:
        try:
            return save_master_taxonomy(conn, taxonomy, channel_id=channel_id, source_engine="dashboard_ui")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/merge")
def merge_topics(
    payload: TaxonomyMergeRequest,
    channel_id: str | None = Query(default=None),
    db_path: Path = Depends(get_db_path),
) -> dict[str, Any]:
    with get_sync_connection(db_path) as conn:
        resolved_id = resolve_channel_id(conn, channel_id)
        if not resolved_id:
            raise HTTPException(status_code=404, detail="No active channel found.")
        try:
            return merge_taxonomy_topics(
                conn,
                channel_id=resolved_id,
                source_topic_key=payload.source_topic_key,
                target_topic_key=payload.target_topic_key,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

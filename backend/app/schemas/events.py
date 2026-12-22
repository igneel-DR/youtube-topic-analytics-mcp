"""SSE event payload models emitted by the WAL-mode event watcher."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class SSEEvent(BaseModel):
    """Structured Server-Sent Event pushed to connected dashboard clients."""

    event: str = Field(..., description="Event name: 'snapshot', 'pipeline_event', 'data_updated'.")
    data: dict[str, Any] = Field(default_factory=dict)

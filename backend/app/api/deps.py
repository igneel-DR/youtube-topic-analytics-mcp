"""Shared FastAPI dependencies."""

from __future__ import annotations

from pathlib import Path

from fastapi import Request

from app.config import Settings, get_settings
from app.services.event_bus import SQLiteEventBroadcaster


def get_app_settings() -> Settings:
    return get_settings()


def get_db_path() -> Path:
    return get_settings().resolved_db_path()


def get_broadcaster(request: Request) -> SQLiteEventBroadcaster:
    return request.app.state.broadcaster

"""Root API v1 router aggregating all domain routers."""

from __future__ import annotations

from fastapi import APIRouter

from app.api import analytics, channels, pipeline, taxonomy

api_router = APIRouter(prefix="/api")
api_router.include_router(channels.router)
api_router.include_router(pipeline.router)
api_router.include_router(taxonomy.router)
api_router.include_router(analytics.router)

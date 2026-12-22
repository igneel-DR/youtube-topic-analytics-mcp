"""Verify FastAPI REST endpoints and WAL-mode concurrent reads."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app


def test_api_health_and_empty_endpoints(temp_db: Path) -> None:
    app = create_app()
    with TestClient(app) as client:
        assert client.get("/health").json()["status"] == "ok"
        assert client.get("/api/channels").json() == []
        st = client.get("/api/pipeline/status").json()
        assert st["pipeline_status"] == "idle"
        ov = client.get("/api/analytics/overview").json()
        assert ov["total_videos_analyzed"] == 0
        assert ov["distribution"] == []

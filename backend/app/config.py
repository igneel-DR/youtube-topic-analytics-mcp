"""Application configuration loaded from environment variables via pydantic-settings."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Project root defaults relative to backend/app/config.py
_BACKEND_DIR = Path(__file__).resolve().parent.parent
_PROJECT_ROOT = _BACKEND_DIR.parent


class Settings(BaseSettings):
    """Central configuration shared by FastMCP server and FastAPI backend."""

    model_config = SettingsConfigDict(
        env_file=(_PROJECT_ROOT / ".env", _BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Storage paths
    sqlite_db_path: Path = Field(default=_PROJECT_ROOT / "data" / "topic_analytics.db")
    tmp_audio_dir: Path = Field(default=_PROJECT_ROOT / "data" / "tmp_audio")

    # FastAPI settings
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    sse_poll_interval_sec: float = Field(default=1.0, ge=0.25, le=10.0)

    # Chunking parameters (5–8 minutes)
    min_chunk_sec: float = Field(default=300.0, ge=30.0)
    target_chunk_sec: float = Field(default=390.0, ge=60.0)
    max_chunk_sec: float = Field(default=480.0, ge=120.0)
    min_chapter_sec: float = Field(default=60.0, ge=10.0)

    # Multilingual subtitles
    preferred_languages: str = "en,ar,ary,ar-MA,fr"

    # Human-like yt-dlp throttling & 429 cooldown
    yt_sleep_interval: float = Field(default=6.0, ge=0.0)
    yt_max_sleep_interval: float = Field(default=15.0, ge=0.0)
    yt_sleep_interval_subtitles: float = Field(default=5.0, ge=0.0)
    yt_429_cooldown_sec: float = Field(default=600.0, ge=0.0)
    yt_wait_on_429: bool = False  # If True, sleeps yt_429_cooldown_sec; if False, pauses cleanly in SQLite

    # Optional browser cookies (supports both YT_COOKIES_* and YTDLP_COOKIES_* env names)
    yt_cookies_browser: str | None = None
    yt_cookies_file: Path | None = None
    ytdlp_cookies_from_browser: str | None = None
    ytdlp_cookies_file: Path | None = None

    @property
    def effective_cookies_browser(self) -> str | None:
        raw = self.yt_cookies_browser or self.ytdlp_cookies_from_browser
        return raw.strip() if raw and raw.strip() else None

    @property
    def effective_cookies_file(self) -> Path | None:
        raw = self.yt_cookies_file or self.ytdlp_cookies_file
        if not raw:
            return None
        path = Path(raw)
        if not path.is_absolute():
            path = (_PROJECT_ROOT / path).resolve()
        return path if path.exists() else None

    # Audio STT fallback
    stt_provider: Literal["faster_whisper", "groq", "openai", "none"] = "faster_whisper"
    faster_whisper_model: str = "small"
    faster_whisper_device: str = "auto"
    faster_whisper_compute_type: str = "default"
    groq_api_key: str | None = None
    openai_api_key: str | None = None

    # Optional secondary direct LLM / Ollama mode
    llm_provider: Literal["none", "gemini", "openai", "deepseek", "ollama"] = "none"
    llm_model: str | None = None
    llm_base_url: str | None = None
    llm_api_key: str | None = None
    gemini_api_key: str | None = None
    deepseek_api_key: str | None = None
    ollama_base_url: str = "http://localhost:11434/v1"
    llm_concurrency: int = Field(default=4, ge=1, le=32)
    llm_rpm: int = Field(default=60, ge=1, le=2000)

    # Logging
    log_level: str = "INFO"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def preferred_language_list(self) -> list[str]:
        return [lang.strip() for lang in self.preferred_languages.split(",") if lang.strip()]

    def resolved_db_path(self) -> Path:
        path = Path(self.sqlite_db_path)
        if not path.is_absolute():
            path = (_PROJECT_ROOT / path).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def resolved_tmp_audio_dir(self) -> Path:
        path = Path(self.tmp_audio_dir)
        if not path.is_absolute():
            path = (_PROJECT_ROOT / path).resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached singleton Settings instance."""
    return Settings()

"""Subtitle-first multilingual transcript extractor with audio STT fallback."""

from __future__ import annotations

import importlib.util
import logging
import random
import re
import time
from pathlib import Path
from typing import Any

from app.config import Settings
from app.services.chunker import TranscriptSegment

logger = logging.getLogger(__name__)


class YouTubeRateLimitError(RuntimeError):
    """Raised when YouTube returns HTTP 429 / Too Many Requests during subtitle extraction."""


def is_rate_limit_error(exc: Exception | str) -> bool:
    """Detect HTTP 429 / Too Many Requests errors from httpx or yt-dlp."""
    msg = str(exc).lower()
    return "429" in msg or "too many requests" in msg

_TIME_RE = re.compile(
    r"(?P<h>\d{1,2}):(?P<m>\d{2}):(?P<s>\d{2})(?:[.,](?P<ms>\d{1,3}))?"
    r"|(?P<m2>\d{1,2}):(?P<s2>\d{2})(?:[.,](?P<ms2>\d{1,3}))?"
)
_VTT_CUE_TAG_RE = re.compile(r"<[^>]+>")


def _parse_timestamp(raw: str) -> float | None:
    match = _TIME_RE.search(raw.strip())
    if not match:
        return None
    if match.group("h") is not None:
        h = int(match.group("h"))
        m = int(match.group("m"))
        s = int(match.group("s"))
        ms_raw = match.group("ms") or "0"
    else:
        h = 0
        m = int(match.group("m2"))
        s = int(match.group("s2"))
        ms_raw = match.group("ms2") or "0"
    ms = int(ms_raw.ljust(3, "0")[:3])
    return h * 3600 + m * 60 + s + ms / 1000.0


def _clean_cue_text(text: str) -> str:
    text = _VTT_CUE_TAG_RE.sub("", text)
    text = text.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&nbsp;", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def parse_vtt_or_srt(content: str) -> list[TranscriptSegment]:
    """
    Parse WebVTT or SRT subtitle text into normalized TranscriptSegment items.
    Handles rolling YouTube auto-caption duplicates and preserves EN/AR/Darija/FR UTF-8.
    """
    if not content or not content.strip():
        return []

    normalized = content.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
    blocks = re.split(r"\n{2,}", normalized)

    raw_segments: list[TranscriptSegment] = []
    for block in blocks:
        lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
        if not lines:
            continue
        if lines[0].startswith(("WEBVTT", "NOTE", "STYLE", "REGION", "Kind:", "Language:")):
            continue

        time_line_idx = -1
        for i, line in enumerate(lines):
            if "-->" in line:
                time_line_idx = i
                break
        if time_line_idx == -1:
            continue

        parts = lines[time_line_idx].split("-->")
        if len(parts) < 2:
            continue
        start_sec = _parse_timestamp(parts[0])
        end_sec = _parse_timestamp(parts[1])
        if start_sec is None or end_sec is None or end_sec < start_sec:
            continue

        cue_text = _clean_cue_text(" ".join(lines[time_line_idx + 1 :]))
        if not cue_text:
            continue

        # Deduplicate rolling YouTube auto-captions where the new cue repeats the previous tail
        if raw_segments:
            prev = raw_segments[-1]
            if cue_text == prev.text:
                prev.end_sec = max(prev.end_sec, end_sec)
                continue
            if cue_text.startswith(prev.text) and len(cue_text) > len(prev.text):
                delta = cue_text[len(prev.text) :].strip()
                if delta:
                    raw_segments.append(TranscriptSegment(start_sec=start_sec, end_sec=end_sec, text=delta))
                else:
                    prev.end_sec = max(prev.end_sec, end_sec)
                continue
            # Also handle 1-line overlap where previous cue's suffix matches current prefix
            prev_words = prev.text.split()
            curr_words = cue_text.split()
            overlap = 0
            max_ov = min(len(prev_words), len(curr_words), 12)
            for k in range(max_ov, 0, -1):
                if prev_words[-k:] == curr_words[:k]:
                    overlap = k
                    break
            if overlap > 0 and overlap >= min(2, len(curr_words)):
                trimmed = " ".join(curr_words[overlap:]).strip()
                if not trimmed:
                    prev.end_sec = max(prev.end_sec, end_sec)
                    continue
                cue_text = trimmed

        raw_segments.append(TranscriptSegment(start_sec=start_sec, end_sec=end_sec, text=cue_text))

    return raw_segments


def _select_subtitle_track(
    info: dict[str, Any],
    preferred_languages: list[str],
) -> tuple[str | None, str | None, str | None]:
    """
    Choose best available subtitle track with manual-first priority.
    Returns (lang_code, source_type, format_url).
    """
    manual_subs: dict[str, list[dict[str, Any]]] = info.get("subtitles") or {}
    auto_subs: dict[str, list[dict[str, Any]]] = info.get("automatic_captions") or {}

    video_lang = info.get("language")
    candidates: list[str] = []
    if video_lang:
        candidates.append(str(video_lang))
    candidates.extend(preferred_languages)

    def _pick_from(pool: dict[str, list[dict[str, Any]]]) -> tuple[str | None, str | None]:
        # First pass: exact or prefix match against priority list
        for pref in candidates:
            for key, formats in pool.items():
                if key == pref or key.startswith(f"{pref}-") or pref.startswith(f"{key}-"):
                    for fmt in formats:
                        if fmt.get("ext") in ("vtt", "srt") and fmt.get("url"):
                            return key, str(fmt["url"])
        # Second pass: any available vtt/srt track
        for key, formats in pool.items():
            for fmt in formats:
                if fmt.get("ext") in ("vtt", "srt") and fmt.get("url"):
                    return key, str(fmt["url"])
        return None, None

    lang, url = _pick_from(manual_subs)
    if url:
        return lang, "manual_sub", url

    lang, url = _pick_from(auto_subs)
    if url:
        return lang, "auto_sub", url

    return None, None, None


def _load_cookies_jar(cookies_file: Path | None):
    """Load Netscape-format cookies.txt for authenticated timedtext subtitle requests."""
    if not cookies_file or not cookies_file.exists():
        return None
    try:
        from http.cookiejar import MozillaCookieJar

        jar = MozillaCookieJar(str(cookies_file))
        jar.load(ignore_discard=True, ignore_expires=True)
        return jar
    except Exception as exc:
        logger.warning("Could not load cookies file %s for httpx: %s", cookies_file, exc)
        return None


def _fetch_url_text(
    url: str,
    timeout: float = 20.0,
    max_retries: int = 2,
    cookies_file: Path | None = None,
) -> str:
    """
    Fetch subtitle text with optional cookies.
    Raises YouTubeRateLimitError immediately on HTTP 429 so the ingestion stage
    can pause or cool down cleanly instead of hammering YouTube's IP limiter.
    """
    import httpx

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9,ar;q=0.8,fr;q=0.7",
    }
    cookies = _load_cookies_jar(cookies_file)
    with httpx.Client(
        timeout=timeout,
        follow_redirects=True,
        headers=headers,
        cookies=cookies,
    ) as client:
        for attempt in range(max_retries + 1):
            resp = client.get(url)
            if resp.status_code == 429:
                raise YouTubeRateLimitError(
                    f"HTTP 429 Too Many Requests while fetching subtitles: {url[:120]}"
                )
            if resp.status_code >= 500:
                if attempt == max_retries:
                    resp.raise_for_status()
                wait_sec = (3.0 * (2**attempt)) + random.uniform(0.5, 1.5)
                logger.warning(
                    "YouTube returned HTTP %s for subtitles; retrying in %.1fs (%d/%d)",
                    resp.status_code,
                    wait_sec,
                    attempt + 1,
                    max_retries,
                )
                time.sleep(wait_sec)
                continue
            resp.raise_for_status()
            return resp.content.decode("utf-8", errors="replace")
    raise RuntimeError("Subtitle fetch exhausted retries.")


def _stt_backend_available(settings: Settings) -> bool:
    """Check whether the configured STT fallback is actually usable BEFORE downloading audio."""
    if settings.stt_provider == "none":
        return False
    if settings.stt_provider == "faster_whisper":
        return importlib.util.find_spec("faster_whisper") is not None
    if settings.stt_provider == "groq":
        return bool(settings.groq_api_key)
    if settings.stt_provider == "openai":
        return bool(settings.openai_api_key)
    return False


def _transcribe_with_audio_fallback(
    video_id: str,
    video_url: str,
    settings: Settings,
) -> tuple[list[TranscriptSegment], str | None, str | None]:
    """
    Download temporary audio via yt-dlp, transcribe with faster-whisper / Groq / OpenAI,
    and ALWAYS delete the temporary audio file inside a finally block.
    """
    if not _stt_backend_available(settings):
        logger.debug(
            "Skipping audio download for %s: STT provider '%s' not installed/configured.",
            video_id,
            settings.stt_provider,
        )
        return [], None, None

    tmp_dir: Path = settings.resolved_tmp_audio_dir()
    downloaded_path: Path | None = None

    try:
        import yt_dlp

        ydl_opts = {
            "format": "bestaudio/best",
            "outtmpl": str(tmp_dir / f"{video_id}.%(ext)s"),
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(video_url, download=True)
            ext = info.get("ext", "webm")
            candidate = tmp_dir / f"{video_id}.{ext}"
            if candidate.exists():
                downloaded_path = candidate
            else:
                matches = list(tmp_dir.glob(f"{video_id}.*"))
                if matches:
                    downloaded_path = matches[0]

        if downloaded_path is None or not downloaded_path.exists():
            logger.warning("Audio download produced no file for video %s", video_id)
            return [], None, None

        if settings.stt_provider == "faster_whisper":
            from faster_whisper import WhisperModel

            model = WhisperModel(
                settings.faster_whisper_model,
                device=settings.faster_whisper_device,
                compute_type=settings.faster_whisper_compute_type,
            )
            seg_iter, stt_info = model.transcribe(str(downloaded_path), vad_filter=True)
            segments = [
                TranscriptSegment(
                    start_sec=float(s.start),
                    end_sec=float(s.end),
                    text=str(s.text).strip(),
                )
                for s in seg_iter
                if str(s.text).strip()
            ]
            detected = getattr(stt_info, "language", None)
            return segments, detected, "stt_faster_whisper"

        if settings.stt_provider in ("groq", "openai"):
            api_key = settings.groq_api_key if settings.stt_provider == "groq" else settings.openai_api_key
            if not api_key:
                logger.warning("STT_PROVIDER=%s configured without API key", settings.stt_provider)
                return [], None, None
            base_url = (
                "https://api.groq.com/openai/v1"
                if settings.stt_provider == "groq"
                else "https://api.openai.com/v1"
            )
            model_name = "whisper-large-v3-turbo" if settings.stt_provider == "groq" else "whisper-1"

            import httpx

            with open(downloaded_path, "rb") as audio_file:
                resp = httpx.post(
                    f"{base_url}/audio/transcriptions",
                    headers={"Authorization": f"Bearer {api_key}"},
                    data={"model": model_name, "response_format": "verbose_json"},
                    files={"file": (downloaded_path.name, audio_file, "application/octet-stream")},
                    timeout=300.0,
                )
            resp.raise_for_status()
            payload = resp.json()
            raw_segs = payload.get("segments") or []
            segments = [
                TranscriptSegment(
                    start_sec=float(s.get("start", 0.0)),
                    end_sec=float(s.get("end", 0.0)),
                    text=str(s.get("text", "")).strip(),
                )
                for s in raw_segs
                if str(s.get("text", "")).strip()
            ]
            return segments, payload.get("language"), f"stt_{settings.stt_provider}"

        return [], None, None
    except Exception as exc:
        logger.warning("Audio STT fallback failed for %s: %s", video_id, exc)
        return [], None, None
    finally:
        # Always remove temporary audio immediately to save disk space
        if downloaded_path and downloaded_path.exists():
            try:
                downloaded_path.unlink()
                logger.debug("Deleted temp audio %s", downloaded_path.name)
            except OSError:
                pass
        for leftover in tmp_dir.glob(f"{video_id}.*"):
            try:
                leftover.unlink()
            except OSError:
                pass


def fetch_video_transcript(
    video_id: str,
    video_url: str,
    video_info: dict[str, Any],
    settings: Settings,
) -> tuple[list[TranscriptSegment], str | None, str | None]:
    """
    Subtitle-first transcription strategy:
      1. Manual subtitles in preferred/spoken language (EN, AR, Darija, FR).
      2. Auto-generated subtitles (deduplicated rolling cues).
      3. Temporary audio download + STT fallback (auto-deleted immediately).
    """
    lang, source, sub_url = _select_subtitle_track(video_info, settings.preferred_language_list)
    if sub_url and source:
        try:
            raw_text = _fetch_url_text(sub_url, cookies_file=settings.effective_cookies_file)
            segments = parse_vtt_or_srt(raw_text)
            if segments:
                return segments, lang, source
        except YouTubeRateLimitError:
            # Propagate immediately so ingestion pauses/cools down cleanly at this exact video
            raise
        except Exception as exc:
            if is_rate_limit_error(exc):
                raise YouTubeRateLimitError(str(exc)) from exc
            logger.warning("Subtitle download failed for %s (%s): %s", video_id, source, exc)

    return _transcribe_with_audio_fallback(video_id, video_url, settings)

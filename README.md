<div align="center">

# YouTube Channel Topic Analytics & Visualization Platform

**Zero-API-Key, MCP-First** analytics engine that ingests 200+ long-form YouTube videos, extracts multilingual timestamped transcripts, runs a **Two-Pass Map-Reduce AI Pipeline** directly through your MCP Agent (**Antigravity IDE**, **Claude Desktop**), and streams **exact time-weighted topic percentages** into a live React dashboard.

<p>
  <img src="https://img.shields.io/badge/MCP-FastMCP%20Server-6366f1?style=for-the-badge" alt="FastMCP" />
  <img src="https://img.shields.io/badge/Python-3.12+-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/FastAPI-Backend-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/React-TypeScript%20+%20Recharts-61DAFB?style=for-the-badge&logo=react&logoColor=black" alt="React" />
  <img src="https://img.shields.io/badge/SQLite-WAL%20Mode-003B57?style=for-the-badge&logo=sqlite&logoColor=white" alt="SQLite WAL" />
  <img src="https://img.shields.io/badge/Docker-Compose%20Ready-2496ED?style=for-the-badge&logo=docker&logoColor=white" alt="Docker" />
</p>

</div>

---

## Key Features

| Feature | Description |
| :--- | :--- |
| **Zero Paid API Keys** | Your MCP-enabled AI Agent acts as the classification engine directly via `FastMCP`. Optional `.env` support for Gemini / OpenAI / DeepSeek / Ollama is also included. |
| **Two-Pass Map-Reduce** | **Pass 1** discovers open topics per 5-8 min chunk -> **Reduce** consolidates them into 10-20 mutually exclusive Master Topics -> **Pass 2** strictly classifies every chunk against locked enum keys. |
| **Exact Time-Weighting** | Computes share strictly by duration in seconds (`SUM(chunk_sec) / total_sec * 100`), eliminating video-count bias. |
| **429-Resilient Two-Stage Ingestion** | **Stage 1** runs fast `extract_flat=True` discovery (`discovered`). **Stage 2** extracts subtitles one video at a time with randomized delays (`6-15s`), optional cookies, and clean HTTP `429` pause/resume. |
| **Multilingual Subtitles** | Handles **English, Arabic, Moroccan Darija, and French** with rolling VTT cue deduplication and optional `faster-whisper` audio fallback (`ffmpeg` included in Docker). |
| **Live WAL + SSE Dashboard** | Both `mcp_server.py` and FastAPI share the same **WAL-mode SQLite** database. Every batch saved by the Agent pushes real-time updates to React via Server-Sent Events. |
| **Timestamped Evidence** | Searchable segment explorer linking straight to the exact second on YouTube (`https://youtu.be/{video_id}?t={start_sec}`). |

---

## Architecture

```mermaid
flowchart LR
    AGENT["AI Agent\n(Antigravity / Claude Desktop)\nZero API Keys"]
    MCP["FastMCP Server\n(backend/mcp_server.py)"]
    DB[("Shared SQLite\nWAL Mode")]
    API["FastAPI Backend\n(REST + SSE Poller)"]
    UI["React Dashboard\n(Vite + TS + Recharts)"]

    AGENT <-->|"Stateless Batches\nPass 1 -> Taxonomy -> Pass 2"| MCP
    MCP <-->|"Read / Write"| DB
    DB -->|"PRAGMA data_version\n+ pipeline_events"| API
    API <-->|"Live SSE + REST"| UI
```

---

## Quick Start with Docker (Recommended)

Run the **FastAPI backend** (with `ffmpeg` pre-installed) and the **React + Nginx frontend** (with SSE-ready `/api/` proxy) in one command:

```bash
# 1. Copy environment template
cp .env.example .env

# 2. Build and start both services
docker compose up --build -d
```

| Service | URL |
| :--- | :--- |
| **Analytics Dashboard** | http://localhost:5173 |
| **FastAPI Backend & Docs** | http://localhost:8000/docs |
| **Health Check** | http://localhost:8000/health |

> **Note:** The SQLite database is persisted on your host at `./data/topic_analytics.db`, so your local **MCP Server** (`backend/mcp_server.py`) and the **Dockerized Dashboard** share the exact same database in real time.

To stop the containers:
```bash
docker compose down
```

---

## Local Development Setup (Without Docker)

### 1. Backend
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

# Run unit & integration tests
pytest -v --tb=short

# Start FastAPI server
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend
```powershell
cd frontend
npm install
npm run build   # verify TypeScript + Vite build
npm run dev     # http://localhost:5173
```

---

## Connecting the MCP Server (Zero-API-Key Mode)

Copy [mcp_config.example.json](mcp_config.example.json) into your MCP client configuration (**Antigravity IDE** or **Claude Desktop**) and update the paths to match your machine.

Then prompt your AI Agent:

> "Analyze YouTube channel `https://www.youtube.com/@ChannelHandle` using the `youtube-topic-analytics` MCP tools. Call `ingest_channel`, process all Pass 1 batches, inspect `get_all_raw_topics`, synthesize 10-15 Master Topics with `save_master_taxonomy`, then complete all Pass 2 batches."

If you hit a chat/session limit mid-way through 200+ videos, start a fresh session and say:

> "Call `get_pipeline_status` and resume analyzing the channel."

---

## MCP Tools Reference

| Tool | Stage | Description |
| :--- | :--- | :--- |
| `ingest_channel(channel_url, max_videos?)` | Ingestion | Stage 1 flat discovery (`discovered`) + Stage 2 throttled subtitle extraction into zero-gap 5-8 min chunks. |
| `get_pipeline_status(channel_id?)` | Status | Exact video/chunk counts per state, taxonomy status, and `next_recommended_action`. |
| `get_next_pass1_batch(limit=15)` | Pass 1 | Fetches compact `pending` chunks (timestamps & whitespace stripped). |
| `save_pass1_batch(results)` | Pass 1 | Idempotently saves `raw_topic`, `sub_topics`, and `summary`. |
| `get_all_raw_topics()` | Reduce | Duration-weighted rollup of all discovered raw topics. |
| `save_master_taxonomy(taxonomy)` | Reduce | Versions, saves, and optionally locks (`lock=True`) the Master Taxonomy. |
| `get_next_pass2_batch(limit=20)` | Pass 2 | Returns locked taxonomy keys once + compact `pass1_done` chunks. |
| `save_pass2_batch(results)` | Pass 2 | Strictly validates `master_topic` against locked keys and persists `pass2_done`. |

---

## Key Environment Variables (`.env`)

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `SQLITE_DB_PATH` | `./data/topic_analytics.db` | Shared WAL-mode SQLite file path |
| `YT_SLEEP_INTERVAL` | `6` | Min delay (seconds) between Stage 2 video fetches |
| `YT_MAX_SLEEP_INTERVAL` | `15` | Max randomized delay (seconds) between Stage 2 video fetches |
| `YT_SLEEP_INTERVAL_SUBTITLES` | `5` | Subtitle request pacing inside `yt-dlp` |
| `YT_COOKIES_BROWSER` | *(empty)* | Optional browser name (`firefox`, `edge`, `chrome`) |
| `YT_COOKIES_FILE` | *(empty)* | Optional Netscape `cookies.txt` path (also sent by `httpx`) |
| `YT_WAIT_ON_429` | `false` | `false` pauses cleanly on 429; `true` waits `YT_429_COOLDOWN_SEC` (`600s`) |
| `STT_PROVIDER` | `none` | `none` \| `faster_whisper` \| `groq` \| `openai` |
| `LLM_PROVIDER` | `none` | Optional secondary mode: `none` \| `gemini` \| `openai` \| `deepseek` \| `ollama` |

---

## Project Structure

```text
topic-analytics/
├── docker-compose.yml            # Full-stack Docker orchestration (backend + frontend)
├── mcp_config.example.json       # Ready-to-copy MCP client registration snippet
├── .env.example                  # All config variables (zero hardcoded keys/paths)
├── backend/
│   ├── Dockerfile                # Python 3.12 + ffmpeg + FastAPI
│   ├── mcp_server.py             # Standalone FastMCP stdio entrypoint
│   └── app/
│       ├── api/                  # REST + SSE endpoints (channels, pipeline, taxonomy, analytics)
│       ├── db/                   # Shared WAL-mode SQLite schema & repositories
│       ├── llm/                  # Optional secondary API / Ollama adapters
│       ├── mcp/                  # 8 stateless FastMCP tools + compact payload cleaner
│       ├── schemas/              # Strict Pydantic v2 contracts
│       └── services/             # ingestion, transcriber, chunker, taxonomy, aggregator, event_bus
└── frontend/
    ├── Dockerfile                # Multi-stage Node 22 build -> Nginx 1.27
    ├── nginx.conf                # SPA routing + SSE-ready /api/ proxy
    └── src/                      # React + TypeScript + Tailwind CSS + Recharts dashboard
```

---

## Security & Data Hygiene

- `.env`, `cookies.txt`, and `./data/` (`*.db`, `*.db-wal`, `*.db-shm`) are strictly git-ignored.
- Temporary audio files downloaded during optional STT fallback are deleted immediately in a `finally` block.
- Never commit exported browser cookies or API keys to a public repository.

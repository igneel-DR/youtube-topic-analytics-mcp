"""Standalone stdio entrypoint for the Zero-API-Key FastMCP server."""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure `backend/` is importable regardless of current working directory
_BACKEND_DIR = Path(__file__).resolve().parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from app.config import get_settings  # noqa: E402
from app.db.database import init_db_sync  # noqa: E402
from app.logging_config import configure_logging  # noqa: E402
from app.mcp.server import mcp  # noqa: E402


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    init_db_sync(settings.resolved_db_path())
    mcp.run()


if __name__ == "__main__":
    main()

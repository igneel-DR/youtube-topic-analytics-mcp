"""Provider Protocol, async token-bucket rate limiter, and exponential backoff helper."""

from __future__ import annotations

import asyncio
import random
import time
from collections.abc import Awaitable, Callable
from typing import Protocol, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class LLMProvider(Protocol):
    """Unified structured-output interface for Gemini, OpenAI, DeepSeek, and Ollama."""

    model_name: str

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
    ) -> T: ...


class AsyncRateLimiter:
    """Simple async spacing rate limiter enforcing max requests per minute (RPM)."""

    def __init__(self, rpm: int) -> None:
        self._interval = 60.0 / max(1, rpm)
        self._lock = asyncio.Lock()
        self._next_allowed = 0.0

    async def acquire(self) -> None:
        async with self._lock:
            now = time.monotonic()
            wait_sec = self._next_allowed - now
            if wait_sec > 0:
                await asyncio.sleep(wait_sec)
            self._next_allowed = max(time.monotonic(), self._next_allowed) + self._interval


async def retry_with_backoff(
    coro_fn: Callable[[], Awaitable[T]],
    *,
    max_retries: int = 4,
    base_delay: float = 1.5,
    max_delay: float = 45.0,
) -> T:
    """Retry transient LLM failures with exponential backoff and full jitter."""
    last_exc: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            return await coro_fn()
        except Exception as exc:
            last_exc = exc
            if attempt == max_retries:
                break
            cap = min(max_delay, base_delay * (2**attempt))
            await asyncio.sleep(random.uniform(0.25 * cap, cap))
    assert last_exc is not None
    raise last_exc

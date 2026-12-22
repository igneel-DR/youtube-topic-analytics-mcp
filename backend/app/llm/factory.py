"""Factory instantiating optional secondary LLM providers from Settings."""

from __future__ import annotations

import json
from typing import TypeVar

import httpx
from pydantic import BaseModel

from app.config import Settings
from app.llm.base import LLMProvider

T = TypeVar("T", bound=BaseModel)


class OpenAICompatibleProvider:
    """Supports OpenAI, DeepSeek, and local Ollama via /v1/chat/completions."""

    def __init__(self, *, base_url: str, api_key: str, model_name: str, source_name: str) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self.model_name = model_name
        self.source_name = source_name

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
    ) -> T:
        schema_json = json.dumps(response_model.model_json_schema(), ensure_ascii=False)
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        payload = {
            "model": self.model_name,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "messages": [
                {
                    "role": "system",
                    "content": f"{system_prompt}\nReturn ONLY valid JSON matching schema:\n{schema_json}",
                },
                {"role": "user", "content": user_prompt},
            ],
        }
        async with httpx.AsyncClient(timeout=90.0) as client:
            resp = await client.post(
                f"{self._base_url}/chat/completions",
                headers=headers,
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
        raw_content = data["choices"][0]["message"]["content"]
        return response_model.model_validate_json(raw_content)


def build_llm_provider(settings: Settings) -> LLMProvider | None:
    """Return configured secondary LLM provider or None in zero-API-key MCP mode."""
    provider = settings.llm_provider
    if provider == "none":
        return None
    if provider == "ollama":
        return OpenAICompatibleProvider(
            base_url=settings.llm_base_url or settings.ollama_base_url,
            api_key=settings.llm_api_key or "ollama",
            model_name=settings.llm_model or "qwen2.5:14b",
            source_name="ollama",
        )
    if provider == "deepseek":
        api_key = settings.llm_api_key or settings.deepseek_api_key or ""
        return OpenAICompatibleProvider(
            base_url=settings.llm_base_url or "https://api.deepseek.com/v1",
            api_key=api_key,
            model_name=settings.llm_model or "deepseek-chat",
            source_name="deepseek",
        )
    if provider == "openai":
        api_key = settings.llm_api_key or settings.openai_api_key or ""
        return OpenAICompatibleProvider(
            base_url=settings.llm_base_url or "https://api.openai.com/v1",
            api_key=api_key,
            model_name=settings.llm_model or "gpt-4o-mini",
            source_name="openai",
        )
    if provider == "gemini":
        api_key = settings.llm_api_key or settings.gemini_api_key or ""
        return OpenAICompatibleProvider(
            base_url=settings.llm_base_url or "https://generativelanguage.googleapis.com/v1beta/openai",
            api_key=api_key,
            model_name=settings.llm_model or "gemini-2.0-flash",
            source_name="gemini",
        )
    return None

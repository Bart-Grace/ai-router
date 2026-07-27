from __future__ import annotations

import httpx
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

from app.config import settings


class OllamaModelProvider:
    def __init__(self) -> None:
        self._client: httpx.AsyncClient | None = None
        self._model: OpenAIChatModel | None = None

    def get(self) -> OpenAIChatModel:
        if self._model is None:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(settings.ollama_timeout, connect=5.0)
            )
            self._model = OpenAIChatModel(
                settings.ollama_model,
                provider=OpenAIProvider(
                    base_url=settings.ollama_base_url,
                    api_key="ollama",
                    http_client=self._client,
                ),
            )
        return self._model

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()
        self._client = None
        self._model = None


model_provider = OllamaModelProvider()


async def supports_tools(client: httpx.AsyncClient | None = None) -> bool | None:
    native_base = settings.ollama_base_url.rstrip("/").removesuffix("/v1").rstrip("/")
    url = f"{native_base}/api/show"
    owns_client = client is None
    client = client or httpx.AsyncClient(timeout=5.0)
    try:
        response = await client.post(url, json={"model": settings.ollama_model})
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError):
        return None
    finally:
        if owns_client:
            await client.aclose()
    if not isinstance(payload, dict):
        return None
    capabilities = payload.get("capabilities")
    return "tools" in capabilities if isinstance(capabilities, list) else None

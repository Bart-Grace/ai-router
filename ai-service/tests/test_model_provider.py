from __future__ import annotations

import httpx
import pytest

from app.agent.model import OllamaModelProvider, supports_tools


def _client(handler: object) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))  # type: ignore[arg-type]


async def test_supports_tools_true_when_capability_present() -> None:
    """/api/show lists 'tools' in capabilities → the probe returns True."""

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/show"
        return httpx.Response(200, json={"capabilities": ["completion", "tools"]})

    async with _client(handler) as client:
        assert await supports_tools(client) is True


async def test_supports_tools_false_when_capability_absent() -> None:
    """capabilities without 'tools' → False (the model can't handle function calling)."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"capabilities": ["completion"]})

    async with _client(handler) as client:
        assert await supports_tools(client) is False


async def test_supports_tools_unknown_on_http_error() -> None:
    """Ollama returns an HTTP error → we conclude nothing, the probe returns None."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    async with _client(handler) as client:
        assert await supports_tools(client) is None


async def test_supports_tools_unknown_when_capabilities_missing() -> None:
    """A response without the capabilities field (older Ollama) also yields None."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"model_info": {}})

    async with _client(handler) as client:
        assert await supports_tools(client) is None


async def test_supports_tools_unknown_on_non_object_body() -> None:
    """Valid JSON but not an object (a list) → None instead of an AttributeError at startup."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=["tools"])

    async with _client(handler) as client:
        assert await supports_tools(client) is None


async def test_get_memoizes_the_model() -> None:
    """A second get() returns the same, memoized model object."""
    provider = OllamaModelProvider()
    try:
        first = provider.get()
        assert provider.get() is first
    finally:
        await provider.aclose()


async def test_aclose_resets_state_and_get_rebuilds() -> None:
    """aclose() resets the client and model; the next get() builds the instance from scratch."""
    provider = OllamaModelProvider()
    first = provider.get()

    await provider.aclose()
    assert provider._client is None
    assert provider._model is None

    second = provider.get()
    assert second is not first
    await provider.aclose()


async def test_supports_tools_closes_its_own_client(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without an injected client the probe creates and closes its own client in finally."""
    closed = False

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"capabilities": ["tools"]})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    original_aclose = client.aclose

    async def tracking_aclose() -> None:
        nonlocal closed
        closed = True
        await original_aclose()

    monkeypatch.setattr(client, "aclose", tracking_aclose)
    monkeypatch.setattr("app.agent.model.httpx.AsyncClient", lambda **_: client)

    assert await supports_tools() is True
    assert closed is True

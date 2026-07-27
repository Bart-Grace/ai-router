from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.agent.model import model_provider, supports_tools
from app.api.ratelimit import limiter
from app.api.routes import router
from app.config import settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    try:
        tools_ok = await supports_tools()
    except Exception:
        logger.exception("Capability probe failed — skipping, starting anyway.")
        tools_ok = None
    if tools_ok is False:
        logger.warning(
            "Model '%s' does not report the 'tools' capability (Ollama /api/show) — the "
            "agent path will not work, submissions will fall back to keywords "
            "(routing_path=fallback).",
            settings.ollama_model,
        )
    elif tools_ok is None:
        logger.warning(
            "Could not verify the 'tools' capability of model '%s' via Ollama /api/show.",
            settings.ollama_model,
        )

    try:
        yield
    finally:
        await model_provider.aclose()


async def _ratelimit_handler(request: Request, exc: Exception) -> Response:
    assert isinstance(exc, RateLimitExceeded)
    return _rate_limit_exceeded_handler(request, exc)


_docs_enabled = settings.app_env == "local"

app = FastAPI(
    title="AI Email Router",
    version="1.0.0",
    description=(
        "Internal message-classification service: an LLM agent (tool calling on Ollama) "
        "picks the department and the service sends the e-mail via SMTP with the sender's "
        "address in the `Reply-To` header. All endpoints under `/api/v1` require the "
        "`X-Internal-Token` header."
    ),
    lifespan=lifespan,
    docs_url="/api/v1/docs" if _docs_enabled else None,
    openapi_url="/api/v1/openapi.json" if _docs_enabled else None,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _ratelimit_handler)

app.include_router(router)

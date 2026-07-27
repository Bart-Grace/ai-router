from __future__ import annotations

import asyncio
import logging
import time

from pydantic_ai import capture_run_messages

from app.agent.deps import RouterDeps
from app.agent.model import model_provider
from app.agent.prompt import wrap_message
from app.agent.router import router_agent
from app.agent.trace import build_trace, log_trace
from app.config import settings
from app.domain.routing import RoutingDecision

logger = logging.getLogger(__name__)


async def classify(
    *, sender_email: str, message: str, deps: RouterDeps | None = None
) -> RoutingDecision | None:
    if deps is None:
        deps = RouterDeps(sender_email=sender_email, message=message)
    start = time.monotonic()
    with capture_run_messages() as messages:
        try:
            await asyncio.wait_for(
                router_agent.run(wrap_message(message), deps=deps, model=model_provider.get()),
                timeout=settings.agent_timeout,
            )
        except TimeoutError:
            logger.warning(
                "agent_fallback reason=timeout"
                if deps.decision is None
                else "agent_interrupted reason=timeout decision_kept=true"
            )
        except Exception:
            logger.exception(
                "agent_fallback reason=exception"
                if deps.decision is None
                else "agent_interrupted reason=exception decision_kept=true"
            )
    latency_ms = int((time.monotonic() - start) * 1000)
    deps.trace = build_trace(messages, model=settings.ollama_model, latency_ms=latency_ms)
    if settings.agent_trace:
        log_trace(deps.trace)
    return deps.decision

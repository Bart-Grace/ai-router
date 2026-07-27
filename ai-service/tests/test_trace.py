from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Sequence
from typing import Any

import pytest
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    RetryPromptPart,
    TextPart,
    ToolCallPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

from app.agent.classify import classify
from app.agent.deps import RouterDeps
from app.agent.router import router_agent
from app.config import settings
from app.domain.department import Department
from app.domain.routing import Confidence
from tests.conftest import decision_model

SENDER = "jan.kowalski@firma.pl"


def _trace_payloads(caplog: pytest.LogCaptureFixture) -> list[dict[str, Any]]:
    payloads: list[dict[str, Any]] = []
    for record in caplog.records:
        message = record.getMessage()
        if record.name == "app.agent.trace" and message.startswith("agent_trace "):
            parsed = json.loads(message.removeprefix("agent_trace "))
            assert isinstance(parsed, dict)
            payloads.append(parsed)
    return payloads


async def test_agent_run_emits_structured_trace(caplog: pytest.LogCaptureFixture) -> None:
    """A successful agent run logs one JSON trace entry with the tool call and its metadata."""
    caplog.set_level(logging.INFO, logger="app.agent.trace")
    model = decision_model(
        department=Department.IT, subject="[IT] Awaria laptopa", confidence="high"
    )

    with router_agent.override(model=model):
        decision = await classify(sender_email=SENDER, message="Laptop nie wstaje po update.")

    assert decision is not None
    payloads = _trace_payloads(caplog)
    assert len(payloads) == 1
    trace = payloads[0]
    assert trace["model"] == settings.ollama_model
    assert trace["latency_ms"] >= 0
    assert trace["requests"] >= 1
    assert trace["retries"] == 0
    assert trace["tool_calls"] == [
        {
            "tool": "send_to_department",
            "args": {
                "department": "it",
                "subject": "[IT] Awaria laptopa",
                "confidence": "high",
            },
        }
    ]


async def test_trace_never_contains_message_content(caplog: pytest.LogCaptureFixture) -> None:
    """The trace carries tool arguments and metadata only — the report body must not leak."""
    caplog.set_level(logging.INFO, logger="app.agent.trace")
    secret = "PESEL 90010112345 i numer karty 4111111111111111"
    model = decision_model(department=Department.KADRY, subject="[KADRY] Dane do umowy")

    with router_agent.override(model=model):
        await classify(sender_email=SENDER, message=f"Przesyłam dane do umowy: {secret}")

    assert _trace_payloads(caplog)
    assert secret not in caplog.text
    assert "90010112345" not in caplog.text


async def test_trace_counts_model_retries(caplog: pytest.LogCaptureFixture) -> None:
    """A ModelRetry round-trip (empty subject, then a good one) shows up as retries=1."""
    caplog.set_level(logging.INFO, logger="app.agent.trace")

    def recovering_model() -> FunctionModel:
        def respond(messages: Sequence[ModelMessage], info: AgentInfo) -> ModelResponse:
            tool_returned = any(
                part.part_kind == "tool-return" for message in messages for part in message.parts
            )
            if tool_returned:
                return ModelResponse(parts=[TextPart("Gotowe.")])
            name = info.function_tools[0].name
            retried = any(
                isinstance(part, RetryPromptPart) for message in messages for part in message.parts
            )
            subject = "[KADRY] Wniosek urlopowy" if retried else "   "
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        name,
                        {"department": "kadry", "subject": subject, "confidence": "medium"},
                    )
                ]
            )

        return FunctionModel(respond)

    with router_agent.override(model=recovering_model()):
        decision = await classify(sender_email=SENDER, message="Wniosek o urlop")

    assert decision is not None
    trace = _trace_payloads(caplog)[0]
    assert trace["retries"] == 1
    assert trace["requests"] >= 2


async def test_trace_flag_disables_logging_but_keeps_deps_trace(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AGENT_TRACE=false silences the log entry; the in-memory trace stays for the eval runner."""
    caplog.set_level(logging.INFO, logger="app.agent.trace")
    monkeypatch.setattr(settings, "agent_trace", False)
    deps = RouterDeps(sender_email=SENDER, message="Nie działa drukarka.")
    model = decision_model(department=Department.IT, subject="[IT] Drukarka")

    with router_agent.override(model=model):
        await classify(sender_email=SENDER, message=deps.message, deps=deps)

    assert _trace_payloads(caplog) == []
    assert deps.trace is not None
    assert deps.trace.tool_calls


async def test_deps_expose_confidence_for_eval_runner() -> None:
    """The tool records the declared confidence on deps — the eval runner reads it from there."""
    deps = RouterDeps(sender_email=SENDER, message="Ile dni urlopu mi zostało?")
    model = decision_model(department=Department.KADRY, subject="[KADRY] Urlop", confidence="low")

    with router_agent.override(model=model):
        decision = await classify(sender_email=SENDER, message=deps.message, deps=deps)

    assert decision is not None
    assert deps.confidence is Confidence.LOW
    assert deps.trace is not None
    assert deps.trace.tool_calls[0].args["confidence"] == "low"


async def test_timeout_after_tool_call_keeps_decision_and_trace(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Timeout AFTER a successful tool call: the decision survives, the log says 'interrupted'
    (not 'fallback') and the trace is still built from the captured history."""
    caplog.set_level(logging.INFO, logger="app.agent.trace")
    monkeypatch.setattr(settings, "agent_timeout", 0.3)

    def slow_finish_model() -> FunctionModel:
        async def respond(messages: Sequence[ModelMessage], info: AgentInfo) -> ModelResponse:
            tool_returned = any(
                part.part_kind == "tool-return" for message in messages for part in message.parts
            )
            if tool_returned:
                await asyncio.sleep(1.0)
                return ModelResponse(parts=[TextPart("za późno")])
            name = info.function_tools[0].name
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        name,
                        {"department": "it", "subject": "[IT] Awaria", "confidence": "high"},
                    )
                ]
            )

        return FunctionModel(respond)

    with router_agent.override(model=slow_finish_model()):
        decision = await classify(sender_email=SENDER, message="Padł VPN.")

    assert decision is not None
    assert "agent_interrupted reason=timeout decision_kept=true" in caplog.text
    assert "agent_fallback" not in caplog.text
    trace = _trace_payloads(caplog)[0]
    assert trace["tool_calls"][0]["args"]["department"] == "it"


async def test_exhausted_retries_still_produce_trace(caplog: pytest.LogCaptureFixture) -> None:
    """Run dies on exhausted retries — the trace still reports the requests and retries burned."""
    caplog.set_level(logging.INFO, logger="app.agent.trace")
    model = decision_model(department=Department.IT, subject="[IT] Reset", confidence="ultra")

    with router_agent.override(model=model):
        decision = await classify(sender_email=SENDER, message="Zresetuj mi hasło.")

    assert decision is None
    trace = _trace_payloads(caplog)[0]
    assert trace["requests"] == 3
    assert trace["retries"] >= 2
    assert len(trace["tool_calls"]) == 3
    assert all(call["args"]["confidence"] == "ultra" for call in trace["tool_calls"])


async def test_trace_truncates_long_tool_args(caplog: pytest.LogCaptureFixture) -> None:
    """Tool argument values in the trace are capped, so a runaway subject cannot flood the log."""
    caplog.set_level(logging.INFO, logger="app.agent.trace")
    model = decision_model(department=Department.IT, subject="[IT] " + "x" * 500)

    with router_agent.override(model=model):
        await classify(sender_email=SENDER, message="Nie działa VPN.")

    trace = _trace_payloads(caplog)[0]
    assert len(trace["tool_calls"][0]["args"]["subject"]) == 200


async def test_text_only_run_traces_zero_tool_calls(caplog: pytest.LogCaptureFixture) -> None:
    """The model answers with text instead of a tool call — the trace records an empty call list."""
    caplog.set_level(logging.INFO, logger="app.agent.trace")

    def text_only_model() -> FunctionModel:
        def respond(messages: Sequence[ModelMessage], info: AgentInfo) -> ModelResponse:
            return ModelResponse(parts=[TextPart("Zignorowałem narzędzie.")])

        return FunctionModel(respond)

    with router_agent.override(model=text_only_model()):
        decision = await classify(sender_email=SENDER, message="Wniosek o urlop")

    assert decision is None
    trace = _trace_payloads(caplog)[0]
    assert trace["tool_calls"] == []

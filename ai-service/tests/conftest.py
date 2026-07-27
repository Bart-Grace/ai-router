from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import pytest
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

import app.services.mail as mail_module
from app.api.ratelimit import limiter
from app.domain.department import Department


@pytest.fixture(autouse=True)
def _skip_startup_probe(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _no_probe(*args: Any, **kwargs: Any) -> None:
        return None

    monkeypatch.setattr("app.main.supports_tools", _no_probe)


@pytest.fixture(autouse=True)
def _disable_rate_limit() -> None:
    limiter.enabled = False
    limiter.reset()


def _tool_returned(messages: Sequence[ModelMessage]) -> bool:
    return any(
        isinstance(part, ToolReturnPart)
        for message in messages
        for part in getattr(message, "parts", [])
    )


def decision_model(
    *, department: Department | str, subject: str, confidence: str = "high"
) -> FunctionModel:
    value = department.value if isinstance(department, Department) else department

    def respond(messages: Sequence[ModelMessage], info: AgentInfo) -> ModelResponse:
        if _tool_returned(messages):
            return ModelResponse(parts=[TextPart("Gotowe.")])
        tool_name = info.function_tools[0].name
        return ModelResponse(
            parts=[
                ToolCallPart(
                    tool_name,
                    {"department": value, "subject": subject, "confidence": confidence},
                )
            ]
        )

    return FunctionModel(respond)


@pytest.fixture
def sent_emails(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []

    async def fake_send(
        *,
        department: Department,
        sender_email: str,
        subject: str,
        message_body: str,
    ) -> str:
        calls.append(
            {
                "department": department,
                "sender_email": sender_email,
                "subject": subject,
                "message_body": message_body,
            }
        )
        return "<test-message-id@local.com>"

    monkeypatch.setattr(mail_module, "send_department_email", fake_send)
    return calls

from __future__ import annotations

import json
import logging
from collections.abc import Sequence

from pydantic import BaseModel
from pydantic_ai.messages import ModelMessage, ModelResponse, RetryPromptPart, ToolCallPart

logger = logging.getLogger(__name__)

TRACED_ARGS = ("department", "subject", "confidence")
MAX_ARG_LENGTH = 200


class ToolCallTrace(BaseModel):
    tool: str
    args: dict[str, str]


class AgentTrace(BaseModel):
    model: str
    latency_ms: int
    requests: int
    input_tokens: int
    output_tokens: int
    retries: int
    tool_calls: list[ToolCallTrace]


def build_trace(messages: Sequence[ModelMessage], *, model: str, latency_ms: int) -> AgentTrace:
    tool_calls: list[ToolCallTrace] = []
    retries = 0
    requests = 0
    input_tokens = 0
    output_tokens = 0
    for message in messages:
        if isinstance(message, ModelResponse):
            requests += 1
            input_tokens += message.usage.input_tokens
            output_tokens += message.usage.output_tokens
        for part in message.parts:
            if isinstance(part, ToolCallPart):
                args = part.args_as_dict()
                tool_calls.append(
                    ToolCallTrace(
                        tool=part.tool_name,
                        args={
                            key: str(value)[:MAX_ARG_LENGTH]
                            for key, value in args.items()
                            if key in TRACED_ARGS
                        },
                    )
                )
            elif isinstance(part, RetryPromptPart):
                retries += 1
    return AgentTrace(
        model=model,
        latency_ms=latency_ms,
        requests=requests,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        retries=retries,
        tool_calls=tool_calls,
    )


def log_trace(trace: AgentTrace) -> None:
    logger.info("agent_trace %s", json.dumps(trace.model_dump(), ensure_ascii=False))

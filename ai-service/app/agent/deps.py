from __future__ import annotations

from dataclasses import dataclass

from app.agent.trace import AgentTrace
from app.domain.routing import Confidence, RoutingDecision


@dataclass
class RouterDeps:
    sender_email: str
    message: str
    attempted: bool = False
    decision: RoutingDecision | None = None
    confidence: Confidence | None = None
    trace: AgentTrace | None = None

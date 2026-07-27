from __future__ import annotations

import logging

from app.agent.classify import classify
from app.domain.keywords import fallback_decision
from app.domain.routing import RoutingDecision, RoutingOutcome, RoutingPath
from app.services import mail

logger = logging.getLogger(__name__)


async def route_message(*, sender_email: str, message: str) -> RoutingOutcome:
    decision = await classify(sender_email=sender_email, message=message)
    if decision is not None:
        routing_path = RoutingPath.AGENT
    else:
        decision, routing_path = fallback_decision(message), RoutingPath.FALLBACK

    outcome = await _dispatch(
        decision=decision,
        sender_email=sender_email,
        message=message,
        routing_path=routing_path,
    )

    logger.info(
        "route: department=%s path=%s message_id=%s",
        outcome.department.value,
        outcome.routing_path.value,
        outcome.message_id,
    )
    return outcome


async def _dispatch(
    *,
    decision: RoutingDecision,
    sender_email: str,
    message: str,
    routing_path: RoutingPath,
) -> RoutingOutcome:
    try:
        message_id: str | None = await mail.send_department_email(
            department=decision.department,
            sender_email=sender_email,
            subject=decision.subject,
            message_body=message,
        )
    except mail.MailDeliveryError:
        logger.exception(
            "SMTP delivery failed (path=%s, department: %s)",
            routing_path.value,
            decision.department.value,
        )
        message_id = None

    return RoutingOutcome.from_decision(
        decision,
        sender_email=sender_email,
        message_id=message_id,
        routing_path=routing_path,
    )

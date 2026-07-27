from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field, field_validator

from app.domain.department import Department
from app.domain.emails import email_for

MAX_SUBJECT_LENGTH = 200


class RoutingPath(StrEnum):
    AGENT = "agent"
    FALLBACK = "fallback"


class Confidence(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class DeliveryStatus(StrEnum):
    DELIVERED = "delivered"
    FAILED = "failed"


def sanitize_subject(value: str) -> str:
    collapsed = " ".join(value.split())
    if not collapsed:
        raise ValueError("The 'subject' field cannot be empty. Provide a short subject.")
    return collapsed[:MAX_SUBJECT_LENGTH]


class RoutingDecision(BaseModel):
    department: Department = Field(
        description="Target department. When uncertain — 'other'.",
    )
    subject: str = Field(
        description="Short subject in Polish, format: [DEPARTMENT] concise summary.",
    )

    @field_validator("subject")
    @classmethod
    def _normalize_subject(cls, value: str) -> str:
        return sanitize_subject(value)


class RoutingOutcome(BaseModel):
    department: Department
    routed_to: str
    reply_to: str
    subject: str
    routing_path: RoutingPath
    delivery_status: DeliveryStatus
    message_id: str | None

    @classmethod
    def from_decision(
        cls,
        decision: RoutingDecision,
        *,
        sender_email: str,
        message_id: str | None,
        routing_path: RoutingPath,
    ) -> RoutingOutcome:
        return cls(
            department=decision.department,
            routed_to=email_for(decision.department),
            reply_to=sender_email,
            subject=decision.subject,
            routing_path=routing_path,
            delivery_status=(DeliveryStatus.DELIVERED if message_id else DeliveryStatus.FAILED),
            message_id=message_id,
        )

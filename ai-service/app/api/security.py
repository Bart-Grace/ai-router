from __future__ import annotations

import secrets

from fastapi import HTTPException, Security, status
from fastapi.security import APIKeyHeader

from app.config import settings

internal_token_header = APIKeyHeader(
    name="X-Internal-Token",
    auto_error=False,
    scheme_name="InternalToken",
    description="Internal token shared with the gateway (env `AI_SERVICE_TOKEN`).",
)


async def verify_internal_token(
    x_internal_token: str | None = Security(internal_token_header),
) -> None:
    expected = settings.ai_service_token
    if (
        not expected
        or x_internal_token is None
        or not secrets.compare_digest(x_internal_token.encode("utf-8"), expected.encode("utf-8"))
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing internal token",
        )

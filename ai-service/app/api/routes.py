from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api import health, routing
from app.api.security import verify_internal_token

router = APIRouter()
router.include_router(health.router)
router.include_router(
    routing.router,
    prefix="/api/v1",
    dependencies=[Depends(verify_internal_token)],
    responses={401: {"description": "Missing or invalid `X-Internal-Token` header."}},
)

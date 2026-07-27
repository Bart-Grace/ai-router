from __future__ import annotations

from fastapi import APIRouter

router = APIRouter()


@router.get(
    "/healthz",
    tags=["Health"],
    summary="Liveness probe",
    description='Always `{"status": "ok"}` while the process is serving requests. No auth.',
)
def health() -> dict[str, str]:
    return {"status": "ok"}

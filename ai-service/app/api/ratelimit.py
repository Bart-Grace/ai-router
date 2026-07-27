from __future__ import annotations

from fastapi import Request
from slowapi import Limiter


def _shared_bucket(request: Request) -> str:
    return "route"


limiter = Limiter(key_func=_shared_bucket)

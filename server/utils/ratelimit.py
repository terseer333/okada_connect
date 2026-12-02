"""Tiny in-memory fixed-window rate limiter (single-instance deployments)."""
import time
from collections import defaultdict

from fastapi import HTTPException, Request

from config import settings

_hits: dict[str, list[float]] = defaultdict(list)


def client_ip(request: Request) -> str:
    # Right-most X-Forwarded-For entry is added by the hosting proxy and can't be spoofed by the client.
    forwarded = request.headers.get("x-forwarded-for", "")
    parts = [p.strip() for p in forwarded.split(",") if p.strip()]
    if parts:
        return parts[-1]
    return request.client.host if request.client else "unknown"


def auth_rate_limit(request: Request) -> None:
    limit = settings.AUTH_RATE_LIMIT_PER_MINUTE
    if limit <= 0:
        return
    key = f"{request.url.path}:{client_ip(request)}"
    now = time.monotonic()
    window = [t for t in _hits[key] if now - t < 60]
    if len(window) >= limit:
        _hits[key] = window
        raise HTTPException(status_code=429, detail="Too many attempts. Please wait a minute and try again.")
    window.append(now)
    _hits[key] = window


def reset() -> None:
    _hits.clear()

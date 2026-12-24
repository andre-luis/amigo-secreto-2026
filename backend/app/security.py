import hmac
import secrets
import threading
import time
from collections import defaultdict, deque
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request

from app.config import Settings, get_settings
from app.errors import AppError


def new_token() -> str:
    return secrets.token_urlsafe(32)


def require_admin(
    settings: Annotated[Settings, Depends(get_settings)],
    x_admin_secret: Annotated[str | None, Header()] = None,
) -> None:
    # 404 (e não 401/403) para esconder a existência da área administrativa.
    if not x_admin_secret or not hmac.compare_digest(
        x_admin_secret.encode(), settings.admin_secret.encode()
    ):
        raise HTTPException(status_code=404)


def client_ip(request: Request) -> str:
    # Atrás do Caddy, o último item do X-Forwarded-For é o IP visto pelo proxy.
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


class RateLimiter:
    """Janela deslizante em memória (o backend roda com um único processo)."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window_seconds: int = 3600) -> None:
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] > window_seconds:
                hits.popleft()
            if len(hits) >= limit:
                raise AppError(
                    429, "RATE_LIMITED", "Muitas tentativas. Aguarde um pouco e tente de novo."
                )
            hits.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


signup_limiter = RateLimiter()
clue_limiter = RateLimiter()


def limit_signup(request: Request, settings: Annotated[Settings, Depends(get_settings)]) -> None:
    signup_limiter.check(client_ip(request), settings.signup_rate_limit_per_hour)

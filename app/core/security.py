import os
import threading
import time
from collections import defaultdict, deque

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        return response


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Lightweight sliding-window rate limiter safe for single-instance Render deployments."""

    def __init__(self, app):
        super().__init__(app)
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _is_enabled(self) -> bool:
        return os.getenv("RATE_LIMIT_ENABLED", "true").strip().lower() not in {"0", "false", "no"}

    def _limit_for_path(self, path: str) -> int:
        default_limit = int(os.getenv("RATE_LIMIT_PER_MINUTE", "120"))
        if path.startswith("/auth/"):
            return int(os.getenv("AUTH_RATE_LIMIT_PER_MINUTE", str(min(default_limit, 30))))
        return default_limit

    async def dispatch(self, request: Request, call_next):
        if not self._is_enabled() or request.url.path in {"/", "/health", "/health/live", "/health/ready"}:
            return await call_next(request)

        client_ip = request.client.host if request.client else "unknown"
        bucket_key = f"{client_ip}:{request.url.path.split('/')[1] if '/' in request.url.path else 'root'}"
        limit = max(1, self._limit_for_path(request.url.path))
        now = time.monotonic()
        window_start = now - 60.0

        with self._lock:
            q = self._hits[bucket_key]
            while q and q[0] < window_start:
                q.popleft()
            if len(q) >= limit:
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Rate limit exceeded. Please retry shortly."},
                    headers={"Retry-After": "60"},
                )
            q.append(now)

        return await call_next(request)

import contextvars
import json
import logging
import re
import time
import uuid
from typing import Any

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

_correlation_id_ctx: contextvars.ContextVar[str] = contextvars.ContextVar(
    "correlation_id", default=""
)

_SENSITIVE_PATTERNS = [
    re.compile(r"(Bearer\s+)[A-Za-z0-9\-_\.]+", re.IGNORECASE),
    re.compile(r"(postgres(?:ql)?(?:\+\w+)?://[^:\s]+:)[^@\s]+(@)", re.IGNORECASE),
    re.compile(r"(AIza[0-9A-Za-z\-_]{12,})"),
    re.compile(r"(tvly-[0-9A-Za-z\-_]{8,})", re.IGNORECASE),
]


def get_correlation_id() -> str:
    return _correlation_id_ctx.get()


def redact_sensitive(text: str) -> str:
    result = text
    result = _SENSITIVE_PATTERNS[0].sub(r"\1[REDACTED]", result)
    result = _SENSITIVE_PATTERNS[1].sub(r"\1[REDACTED]\2", result)
    result = _SENSITIVE_PATTERNS[2].sub("[REDACTED_GOOGLE_KEY]", result)
    result = _SENSITIVE_PATTERNS[3].sub("[REDACTED_TAVILY_KEY]", result)
    return result


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": self.formatTime(record, self.datefmt),
            "level": record.levelname,
            "logger": record.name,
            "correlation_id": get_correlation_id(),
            "message": redact_sensitive(record.getMessage()),
        }
        for key in ("method", "path", "status_code", "duration_ms", "error_category"):
            val = getattr(record, key, None)
            if val is not None:
                payload[key] = val
        return json.dumps(payload, ensure_ascii=False)


def configure_logging() -> logging.Logger:
    logger = logging.getLogger("nexus_ai")
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


class ObservabilityMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        self.logger = configure_logging()

    async def dispatch(self, request: Request, call_next):
        incoming_id = request.headers.get("X-Correlation-ID", "").strip()
        correlation_id = incoming_id[:64] if incoming_id else uuid.uuid4().hex
        token = _correlation_id_ctx.set(correlation_id)
        start = time.perf_counter()

        try:
            response = await call_next(request)
        except Exception:
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            self.logger.error(
                "Unhandled request error",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": 500,
                    "duration_ms": duration_ms,
                    "error_category": "internal_error",
                },
            )
            _correlation_id_ctx.reset(token)
            raise

        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        response.headers["X-Correlation-ID"] = correlation_id
        self.logger.info(
            "Request completed",
            extra={
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
            },
        )
        _correlation_id_ctx.reset(token)
        return response

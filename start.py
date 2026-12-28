import os
import sys
import uvicorn

from app.core.logging import redact_sensitive

print("NEXUS START: importing application...", flush=True)

try:
    from app.main import app
except Exception as exc:
    print(
        f"NEXUS START ERROR: {type(exc).__name__}: {redact_sensitive(str(exc))}",
        file=sys.stderr,
        flush=True,
    )
    sys.exit(1)

print("NEXUS START: application imported successfully", flush=True)

port = int(os.environ.get("PORT", 10000))
log_level = os.environ.get("LOG_LEVEL", "info").strip().lower() or "info"

print(f"NEXUS START: starting server on 0.0.0.0:{port}", flush=True)

if __name__ == "__main__":
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=port,
        log_level=log_level,
    )

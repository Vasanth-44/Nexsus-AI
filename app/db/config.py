import os
from pathlib import Path
from typing import Any, Dict, List
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse


def get_data_dir() -> Path:
    data_dir = Path(os.getenv("NEXUS_DATA_DIR", "."))
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def normalize_database_url(raw_url: str) -> str:
    url = raw_url.strip()
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://") and "+psycopg" not in url.split("://", 1)[0]:
        url = "postgresql+psycopg://" + url[len("postgresql://") :]

    if url.startswith("postgresql+psycopg://"):
        parsed = urlparse(url)
        hostname = (parsed.hostname or "").lower()
        query = dict(parse_qsl(parsed.query, keep_blank_values=True))
        if hostname not in {"localhost", "127.0.0.1", "::1"} and "sslmode" not in query:
            query["sslmode"] = "require"
        url = urlunparse(parsed._replace(query=urlencode(query)))

    return url


def get_database_url() -> str:
    raw = os.getenv("DATABASE_URL", "").strip()
    if raw:
        return normalize_database_url(raw)

    override = os.getenv("NEXUS_DB_PATH", "").strip()
    if override:
        db_path = Path(override)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{db_path.resolve().as_posix()}"

    db_path = get_data_dir() / "nexus.db"
    return f"sqlite:///{db_path.resolve().as_posix()}"


def get_direct_database_url() -> str:
    direct = os.getenv("DIRECT_DATABASE_URL", "").strip()
    if direct:
        return normalize_database_url(direct)
    return get_database_url()


def is_postgres_url(url: str) -> bool:
    return url.startswith("postgresql")


def is_pooled_postgres_url(url: str) -> bool:
    if not is_postgres_url(url):
        return False
    hostname = (urlparse(url).hostname or "").lower()
    return "-pooler" in hostname


def classify_connection_type(url: str) -> str:
    if not is_postgres_url(url):
        return "sqlite"
    parsed = urlparse(url)
    hostname = (parsed.hostname or "").lower()
    if "neon.tech" in hostname:
        return "neon-pooled" if "-pooler" in hostname else "neon-direct"
    return "postgres-pooled" if "-pooler" in hostname else "postgres-direct"


def get_psycopg_conninfo(url: str) -> str:
    """Return a psycopg3-compatible libpq/URI conninfo string (without +psycopg)."""
    normalized = normalize_database_url(url)
    if normalized.startswith("postgresql+psycopg://"):
        return "postgresql://" + normalized[len("postgresql+psycopg://") :]
    return normalized


def validate_neon_configuration() -> Dict[str, Any]:
    """Inspect DATABASE_URL & DIRECT_DATABASE_URL characteristics without exposing secrets."""
    runtime_url = get_database_url()
    direct_url = get_direct_database_url()
    warnings: List[str] = []

    runtime_type = classify_connection_type(runtime_url)
    direct_type = classify_connection_type(direct_url)
    direct_configured = bool(os.getenv("DIRECT_DATABASE_URL", "").strip())

    if is_postgres_url(runtime_url):
        runtime_parsed = urlparse(runtime_url)
        runtime_query = dict(parse_qsl(runtime_parsed.query))
        if runtime_parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
            if runtime_query.get("sslmode") != "require":
                warnings.append("DATABASE_URL should enforce sslmode=require.")
        if runtime_type == "neon-direct":
            warnings.append("DATABASE_URL uses a direct Neon host; prefer the -pooler hostname for runtime queries.")
        if not direct_configured:
            warnings.append("DIRECT_DATABASE_URL is not explicitly set; Alembic and checkpointer will fall back to DATABASE_URL.")
        elif direct_type == "neon-pooled":
            warnings.append("DIRECT_DATABASE_URL uses a -pooler hostname; prefer the direct Neon hostname for migrations.")

    return {
        "runtime_connection_type": runtime_type,
        "direct_connection_type": direct_type,
        "direct_url_configured": direct_configured,
        "warnings": warnings,
    }

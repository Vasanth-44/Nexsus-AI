import os
from pathlib import Path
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


def get_psycopg_conninfo(url: str) -> str:
    """Return a psycopg3-compatible libpq/URI conninfo string (without +psycopg)."""
    normalized = normalize_database_url(url)
    if normalized.startswith("postgresql+psycopg://"):
        return "postgresql://" + normalized[len("postgresql+psycopg://") :]
    return normalized

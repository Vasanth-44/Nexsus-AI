from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.agents.checkpointer import reset_checkpointer
from app.db.session import reset_engine
from app.main import app
from app.services.database import init_db
from app.services.llm import reset_llm_cache
from app.storage.factory import reset_object_storage_cache


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("DIRECT_DATABASE_URL", raising=False)
    monkeypatch.delenv("STORAGE_PROVIDER", raising=False)
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SECRET_KEY", raising=False)
    monkeypatch.delenv("SUPABASE_STORAGE_BUCKET", raising=False)
    monkeypatch.delenv("R2_BUCKET_NAME", raising=False)
    monkeypatch.delenv("R2_ACCESS_KEY_ID", raising=False)
    monkeypatch.delenv("R2_SECRET_ACCESS_KEY", raising=False)
    monkeypatch.delenv("R2_ACCOUNT_ID", raising=False)
    monkeypatch.delenv("R2_ENDPOINT_URL", raising=False)

    monkeypatch.setenv("NEXUS_DATA_DIR", str(data_dir))
    monkeypatch.setenv("NEXUS_DB_PATH", str(data_dir / "nexus.db"))
    monkeypatch.setenv("CHROMA_PERSIST_DIR", str(data_dir / "chroma_db"))
    monkeypatch.setenv("UPLOAD_DIR", str(data_dir / "uploads"))
    monkeypatch.setenv("JWT_SECRET_KEY", "test-jwt-secret-key-for-pytest-only")
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")

    reset_llm_cache()
    reset_object_storage_cache()
    reset_checkpointer()
    reset_engine()
    init_db()
    return data_dir


@pytest.fixture()
def client(isolated_env: Path):
    with TestClient(app) as test_client:
        yield test_client


def create_authenticated_user(
    client: TestClient,
    email: str = "alice@example.com",
    password: str = "StrongPass123!",
    full_name: str = "Alice Tester",
) -> dict:
    res = client.post(
        "/auth/register",
        json={"email": email, "password": password, "full_name": full_name},
    )
    assert res.status_code == 201, res.text
    payload = res.json()
    return {
        "user": payload["user"],
        "user_id": payload["user"]["id"],
        "token": payload["access_token"],
        "headers": {"Authorization": f"Bearer {payload['access_token']}"},
    }


@pytest.fixture()
def auth_a(client: TestClient):
    return create_authenticated_user(client, "alice@example.com", "StrongPass123!", "Alice")


@pytest.fixture()
def auth_b(client: TestClient):
    return create_authenticated_user(client, "bob@example.com", "StrongPass456!", "Bob")

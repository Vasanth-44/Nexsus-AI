from pathlib import Path
from types import SimpleNamespace
from typing import List

from fastapi.testclient import TestClient
from langchain_core.embeddings import Embeddings
from langgraph.checkpoint.memory import InMemorySaver

from app.agents import nexus_graph as ng
from app.db.models import EMBEDDING_DIMENSIONS
from app.main import create_app
from app.routes import nexus as nexus_route
from app.services import vector_store


class DeterministicFakeEmbeddings(Embeddings):
    """Lightweight offline 384-dim embedding function for testing vector storage."""

    def _embed(self, text: str) -> List[float]:
        lower = text.lower()
        base = [
            float(lower.count("python") + 1),
            float(lower.count("fastapi") + 1),
            float(lower.count("kubernetes") + 1),
            float(len(lower) % 17 + 1),
        ]
        return base + [0.0] * (EMBEDDING_DIMENSIONS - len(base))

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> List[float]:
        return self._embed(text)


def test_chat_history_survives_backend_restart(client, auth_a, monkeypatch):
    user_id = auth_a["user_id"]
    headers = auth_a["headers"]

    monkeypatch.setattr(
        ng,
        "llm",
        SimpleNamespace(invoke=lambda prompt: SimpleNamespace(content="learning")),
    )
    monkeypatch.setattr(ng, "detect_progress_update", lambda text: None)
    monkeypatch.setattr(ng, "retrieve_context", lambda query, uid: "")
    monkeypatch.setattr(
        ng,
        "learning_agent",
        lambda user_input, progress, rag, history="": f"Reply to: {user_input}",
    )

    graph_v1 = ng.graph_builder.compile(checkpointer=InMemorySaver())
    monkeypatch.setattr(nexus_route, "nexus_graph", graph_v1)

    r1 = client.post(
        "/nexus/ask",
        json={"user_id": user_id, "message": "Teach me FastAPI", "thread_id": "thread-1"},
        headers=headers,
    )
    assert r1.status_code == 200
    assert r1.json()["result"] == "Reply to: Teach me FastAPI"

    # Simulate backend restart with a brand-new empty InMemorySaver checkpointer
    graph_v2 = ng.graph_builder.compile(checkpointer=InMemorySaver())
    monkeypatch.setattr(nexus_route, "nexus_graph", graph_v2)

    captured_prompts = []

    def capture_router_llm(prompt):
        captured_prompts.append(prompt)
        return SimpleNamespace(content="learning")

    monkeypatch.setattr(ng, "llm", SimpleNamespace(invoke=capture_router_llm))

    r2 = client.post(
        "/nexus/ask",
        json={"user_id": user_id, "message": "Give me exercises", "thread_id": "thread-1"},
        headers=headers,
    )
    assert r2.status_code == 200
    assert any("Teach me FastAPI" in p for p in captured_prompts)

    history = client.get(f"/nexus/history/{user_id}/thread-1", headers=headers).json()["messages"]
    assert [m["role"] for m in history] == ["user", "assistant", "user", "assistant"]


def test_user_document_isolation_and_vector_deletion(client, auth_a, auth_b, isolated_env: Path, monkeypatch):
    user_a = auth_a["user_id"]
    headers_a = auth_a["headers"]
    user_b = auth_b["user_id"]
    headers_b = auth_b["headers"]

    vector_store._embeddings = None
    monkeypatch.setattr(vector_store, "get_embeddings", lambda: DeterministicFakeEmbeddings())

    up_a = client.post(
        "/documents/upload",
        params={"user_id": user_a},
        files={"file": ("alice_resume.txt", b"Python FastAPI developer", "text/plain")},
        headers=headers_a,
    )
    assert up_a.status_code == 200
    doc_a_id = up_a.json()["id"]

    up_b = client.post(
        "/documents/upload",
        params={"user_id": user_b},
        files={"file": ("bob_resume.txt", b"Kubernetes Go developer", "text/plain")},
        headers=headers_b,
    )
    assert up_b.status_code == 200

    docs_b = client.get(f"/documents/{user_b}", headers=headers_b).json()["documents"]
    assert len(docs_b) == 1
    assert docs_b[0]["filename"] == "bob_resume.txt"

    # Cross-user delete blocked by auth (403) and nonexistent id for Bob returns 404
    assert client.delete(f"/documents/{user_a}/{doc_a_id}", headers=headers_b).status_code == 403
    assert client.delete(f"/documents/{user_b}/{doc_a_id}", headers=headers_b).status_code == 404

    results_a = vector_store.search_documents("Python FastAPI", user_a, k=4)
    results_b = vector_store.search_documents("Python FastAPI", user_b, k=4)
    assert any("Python FastAPI" in doc.page_content for doc in results_a)
    assert all("Python FastAPI" not in doc.page_content for doc in results_b)

    del_a = client.delete(f"/documents/{user_a}/{doc_a_id}", headers=headers_a)
    assert del_a.status_code == 200
    assert vector_store.search_documents("Python FastAPI", user_a, k=4) == []
    assert client.get(f"/documents/{user_a}", headers=headers_a).json()["documents"] == []


def test_cors_allows_deployed_frontend_origin(isolated_env: Path, monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "https://nexsus-ai.vercel.app")
    configured_app = create_app()

    with TestClient(configured_app) as test_client:
        allowed_res = test_client.options(
            "/health",
            headers={
                "Origin": "https://nexsus-ai.vercel.app",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert allowed_res.status_code == 200
        assert allowed_res.headers.get("access-control-allow-origin") == "https://nexsus-ai.vercel.app"

        disallowed_res = test_client.options(
            "/health",
            headers={
                "Origin": "https://evil.example.com",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert disallowed_res.headers.get("access-control-allow-origin") is None

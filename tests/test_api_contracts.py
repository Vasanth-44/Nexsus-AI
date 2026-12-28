from pathlib import Path
from unittest.mock import MagicMock

from app.models.schemas import CareerAnalysis


def _collect_all_paths(application) -> list[str]:
    from fastapi.routing import APIRoute

    paths: list[str] = []
    for route in application.routes:
        if isinstance(route, APIRoute):
            paths.append(route.path)
        elif hasattr(route, "original_router") and hasattr(route, "include_context"):
            prefix = getattr(route.include_context, "prefix", "") or ""
            for sub in route.original_router.routes:
                sub_path = getattr(sub, "path", None)
                if sub_path:
                    paths.append(f"{prefix}{sub_path}")
    return paths


def test_root_and_health(client):
    root_res = client.get("/")
    assert root_res.status_code == 200
    assert root_res.json() == {"message": "NEXUS AI is running"}

    health_res = client.get("/health")
    assert health_res.status_code == 200
    body = health_res.json()
    assert body["status"] == "ok"
    assert body["database"] == "connected"
    assert body["storage"] == "connected"
    assert body["checkpointer"] == "ready"
    assert "llm_configured" in body
    assert "tavily_configured" in body
    # Ensure internal backend/vendor names are not leaked in public health payloads
    assert "database_backend" not in body
    assert "storage_provider" not in body
    assert "checkpointer_healthy" not in body

    assert client.get("/health/live").json() == {"status": "alive"}
    assert client.get("/health/ready").status_code == 200


def test_cors_headers(client, monkeypatch):
    res = client.options(
        "/health",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert res.status_code == 200
    assert res.headers.get("access-control-allow-origin") == "http://localhost:3000"
    assert res.headers.get("access-control-allow-credentials") is None

    disallowed = client.options(
        "/health",
        headers={
            "Origin": "https://unapproved.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert disallowed.headers.get("access-control-allow-origin") is None

    # Wildcard '*' is ignored in favor of explicit approved origins
    import app.main as main_mod

    monkeypatch.setenv("CORS_ORIGINS", "*")
    monkeypatch.setenv("FRONTEND_URL", "https://nexus-ai.vercel.app/")
    assert main_mod.get_allowed_origins() == ["https://nexus-ai.vercel.app"]


def test_single_nexus_router_registration(client):
    openapi = client.app.openapi()
    paths = openapi["paths"]
    assert "/nexus/ask" in paths
    assert set(paths["/nexus/ask"].keys()) == {"post"}

    all_paths = _collect_all_paths(client.app)
    assert all_paths.count("/nexus/ask") == 1


def test_progress_crud_and_validation(client, auth_a):
    user_id = auth_a["user_id"]
    headers = auth_a["headers"]

    res = client.get(f"/progress/{user_id}", headers=headers)
    assert res.status_code == 200
    assert res.json() == {"user_id": user_id, "skills": [], "projects": []}

    skill_res = client.post(
        f"/progress/{user_id}/skill",
        params={"skill": "FastAPI", "progress": 80, "status": "in_progress"},
        headers=headers,
    )
    assert skill_res.status_code == 200
    assert skill_res.json()["skills"] == [
        {"skill": "FastAPI", "status": "in_progress", "progress": 80}
    ]

    proj_res = client.post(
        f"/progress/{user_id}/project",
        params={"project": "NEXUS AI", "progress": 100, "status": "completed"},
        headers=headers,
    )
    assert proj_res.status_code == 200
    assert proj_res.json()["projects"] == [
        {"project": "NEXUS AI", "status": "completed", "progress": 100}
    ]

    bad_res = client.post(
        f"/progress/{user_id}/skill",
        params={"skill": "Python", "progress": 150, "status": "in_progress"},
        headers=headers,
    )
    assert bad_res.status_code == 422

    del_skill = client.delete(
        f"/progress/{user_id}/skill",
        params={"skill": "FastAPI"},
        headers=headers,
    )
    assert del_skill.status_code == 200
    assert del_skill.json()["skills"] == []

    del_proj = client.delete(
        f"/progress/{user_id}/project",
        params={"project": "NEXUS AI"},
        headers=headers,
    )
    assert del_proj.status_code == 200
    assert del_proj.json()["projects"] == []


def test_documents_upload_list_delete_and_sanitization(client, auth_a, isolated_env: Path, monkeypatch):
    import app.routes.documents as docs_route

    user_id = auth_a["user_id"]
    headers = auth_a["headers"]

    monkeypatch.setattr(
        docs_route,
        "process_document_bytes",
        lambda content, filename, user_id, doc_id=None: {"filename": filename, "chunks": 3},
    )
    monkeypatch.setattr(docs_route, "remove_document_context", MagicMock())

    bad_ext = client.post(
        "/documents/upload",
        params={"user_id": user_id},
        files={"file": ("malware.exe", b"binary", "application/octet-stream")},
        headers=headers,
    )
    assert bad_ext.status_code == 400

    bad_pdf_sig = client.post(
        "/documents/upload",
        params={"user_id": user_id},
        files={"file": ("fake.pdf", b"NOT_A_REAL_PDF", "application/pdf")},
        headers=headers,
    )
    assert bad_pdf_sig.status_code == 400

    empty_file = client.post(
        "/documents/upload",
        params={"user_id": user_id},
        files={"file": ("empty.txt", b"", "text/plain")},
        headers=headers,
    )
    assert empty_file.status_code == 400

    upload_res = client.post(
        "/documents/upload",
        params={"user_id": user_id},
        files={"file": ("../../resume.txt", b"Python FastAPI LangGraph", "text/plain")},
        headers=headers,
    )
    assert upload_res.status_code == 200
    payload = upload_res.json()
    assert payload["filename"] == "resume.txt"
    assert payload["chunks"] == 3
    doc_id = payload["id"]

    stored_files = list((isolated_env / "uploads" / user_id / doc_id).glob("resume.txt"))
    assert len(stored_files) == 1

    dl_res = client.get(f"/documents/{user_id}/{doc_id}/download", headers=headers)
    assert dl_res.status_code == 200
    assert dl_res.json()["filename"] == "resume.txt"

    list_res = client.get(f"/documents/{user_id}", headers=headers)
    assert list_res.status_code == 200
    assert len(list_res.json()["documents"]) == 1
    assert list_res.json()["documents"][0]["id"] == doc_id

    del_res = client.delete(f"/documents/{user_id}/{doc_id}", headers=headers)
    assert del_res.status_code == 200
    assert client.get(f"/documents/{user_id}", headers=headers).json()["documents"] == []
    assert list((isolated_env / "uploads" / user_id / doc_id).glob("resume.txt")) == []

    missing_del = client.delete(f"/documents/{user_id}/{doc_id}", headers=headers)
    assert missing_del.status_code == 404


def test_career_analyze_contract(client, auth_a, monkeypatch):
    import app.routes.career as career_route

    monkeypatch.setattr(career_route, "retrieve_context", lambda jd, uid: "Python, FastAPI, SQL")
    monkeypatch.setattr(
        career_route,
        "analyze_career",
        lambda jd, ctx: CareerAnalysis(
            match_score=85,
            strong_matches=["Python", "FastAPI"],
            missing_skills=["Kubernetes"],
            resume_gaps=["Add metrics"],
            recommended_projects=["Deploy on K8s"],
            interview_topics=["Async FastAPI"],
            action_plan=["Ship portfolio project"],
        ),
    )

    res = client.post(
        "/career/analyze",
        json={"user_id": auth_a["user_id"], "job_description": "Backend AI Engineer"},
        headers=auth_a["headers"],
    )
    assert res.status_code == 200
    data = res.json()["result"]
    assert data["match_score"] == 85
    assert "Python" in data["strong_matches"]


def test_nexus_ask_threads_and_persistent_history(client, auth_a, monkeypatch):
    import app.routes.nexus as nexus_route

    user_id = auth_a["user_id"]
    headers = auth_a["headers"]

    fake_graph = MagicMock()
    fake_graph.get_state.return_value = None
    fake_graph.invoke.return_value = {
        "result": "Start with LangGraph state machines.",
        "agent_type": "learning",
    }
    monkeypatch.setattr(nexus_route, "nexus_graph", fake_graph)

    created_thread = client.post("/nexus/threads", json={"title": "LangGraph Study"}, headers=headers)
    assert created_thread.status_code == 201
    tid = created_thread.json()["thread_id"]

    ask_res = client.post(
        "/nexus/ask",
        json={"user_id": user_id, "message": "Teach me LangGraph", "thread_id": tid},
        headers=headers,
    )
    assert ask_res.status_code == 200
    assert ask_res.json()["result"] == "Start with LangGraph state machines."
    assert ask_res.json()["agent_type"] == "learning"

    threads = client.get("/nexus/threads", headers=headers).json()["threads"]
    assert len(threads) == 1
    assert threads[0]["title"] == "LangGraph Study"
    assert threads[0]["message_count"] == 2

    renamed = client.patch(
        f"/nexus/history/{user_id}/{tid}",
        json={"title": "LangGraph Mastery"},
        headers=headers,
    )
    assert renamed.status_code == 200
    assert renamed.json()["title"] == "LangGraph Mastery"

    history_res = client.get(f"/nexus/history/{user_id}/{tid}", headers=headers)
    assert history_res.status_code == 200
    messages = history_res.json()["messages"]
    assert len(messages) == 2
    assert messages[0]["role"] == "user"
    assert messages[1]["role"] == "assistant"
    assert messages[1]["agent_type"] == "learning"

    # Simulate cold restart where in-memory checkpointer has no state yet:
    fake_graph.get_state.return_value = None
    ask_res_2 = client.post(
        "/nexus/ask",
        json={"user_id": user_id, "message": "What next?", "thread_id": tid},
        headers=headers,
    )
    assert ask_res_2.status_code == 200
    invoked_state = fake_graph.invoke.call_args[0][0]
    assert len(invoked_state["messages"]) == 3

    clear_res = client.delete(f"/nexus/history/{user_id}/{tid}", headers=headers)
    assert clear_res.status_code == 200
    assert clear_res.json()["deleted"] == 4
    assert client.get(f"/nexus/history/{user_id}/{tid}", headers=headers).json()["messages"] == []
    assert client.get("/nexus/threads", headers=headers).json()["threads"] == []

from types import SimpleNamespace

from app.agents import nodes
from app.models.schemas import GoalAnalysis, Roadmap, RoadmapMilestone, RoadmapPhase, SkillGapAnalysis
from app.services import llm as llm_service
from tools.web_search import web_search


def test_structured_roadmap_crud_and_milestone_progress_sync(client, auth_a, auth_b, monkeypatch):
    import app.routes.roadmap as roadmap_route

    headers_a = auth_a["headers"]
    headers_b = auth_b["headers"]
    user_a = auth_a["user_id"]

    monkeypatch.setattr(
        roadmap_route.graph,
        "invoke",
        lambda payload: {
            "goal": payload["goal"],
            "current_level": "Intermediate",
            "skill_gaps": ["LangGraph", "FastAPI"],
            "roadmap": ["Phase 1: LangGraph", "Phase 2: FastAPI"],
            "phases": [
                {
                    "id": "phase-1",
                    "title": "LangGraph Foundations",
                    "duration": "2 weeks",
                    "description": "State graphs and memory",
                    "resources": ["LangGraph Docs"],
                    "milestones": [
                        {
                            "id": "m1",
                            "title": "Build stateful router",
                            "completed": False,
                            "skill_name": "LangGraph",
                        },
                        {
                            "id": "m2",
                            "title": "Add persistent checkpointer",
                            "completed": False,
                            "skill_name": "LangGraph",
                        },
                    ],
                }
            ],
            "projects": ["Agentic Career Coach"],
            "next_steps": ["Build prototype"],
        },
    )

    create_res = client.post(
        "/roadmap",
        json={
            "goal": "AI Engineer",
            "skills": ["Python"],
            "experience": "1 year",
            "available_time": "10h/week",
            "duration": "4 weeks",
        },
        headers=headers_a,
    )
    assert create_res.status_code == 200
    created = create_res.json()
    roadmap_id = created["id"]
    assert created["current_level"] == "Intermediate"
    assert len(created["phases"]) == 1
    assert created["phases"][0]["milestones"][0]["completed"] is False

    # List roadmaps for Alice & verify Bob cannot access Alice's roadmap
    assert len(client.get("/roadmap", headers=headers_a).json()["roadmaps"]) == 1
    assert client.get("/roadmap", headers=headers_b).json()["roadmaps"] == []
    assert client.get(f"/roadmap/{roadmap_id}", headers=headers_b).status_code == 404

    # Toggle milestone m1 -> should set LangGraph skill progress to 50% (1/2)
    toggle_res = client.patch(
        f"/roadmap/{roadmap_id}/milestones/m1",
        json={"completed": True, "sync_to_progress": True},
        headers=headers_a,
    )
    assert toggle_res.status_code == 200
    assert toggle_res.json()["phases"][0]["milestones"][0]["completed"] is True

    progress_res = client.get(f"/progress/{user_a}", headers=headers_a).json()
    assert progress_res["skills"] == [
        {"skill": "LangGraph", "status": "in_progress", "progress": 50}
    ]

    # Toggle milestone m2 -> 100% completed
    client.patch(
        f"/roadmap/{roadmap_id}/milestones/m2",
        json={"completed": True, "sync_to_progress": True},
        headers=headers_a,
    )
    progress_res_2 = client.get(f"/progress/{user_a}", headers=headers_a).json()
    assert progress_res_2["skills"] == [
        {"skill": "LangGraph", "status": "completed", "progress": 100}
    ]

    # Delete roadmap
    assert client.delete(f"/roadmap/{roadmap_id}", headers=headers_a).status_code == 200
    assert client.get("/roadmap", headers=headers_a).json()["roadmaps"] == []


def test_goal_skill_gap_and_roadmap_nodes(monkeypatch):
    def fake_structured(schema):
        if schema is GoalAnalysis:
            return SimpleNamespace(invoke=lambda p: GoalAnalysis(goal="AI Engineer", current_level="Beginner"))
        if schema is SkillGapAnalysis:
            return SimpleNamespace(invoke=lambda p: SkillGapAnalysis(skill_gaps=["LangGraph"]))
        return SimpleNamespace(
            invoke=lambda p: Roadmap(
                goal="AI Engineer",
                current_level="Beginner",
                skill_gaps=["LangGraph"],
                roadmap=["Phase 1"],
                phases=[
                    RoadmapPhase(
                        id="p1",
                        title="Phase 1",
                        duration="1 week",
                        description="Basics",
                        resources=["Docs"],
                        milestones=[RoadmapMilestone(id="m1", title="Read docs", completed=False)],
                    )
                ],
                projects=["Mini Bot"],
                next_steps=["Start today"],
            )
        )

    monkeypatch.setattr(nodes, "get_structured_llm", fake_structured)
    g = nodes.goal_analyzer({"goal": "AI Engineer", "experience": "0"})
    assert g["current_level"] == "Beginner"
    s = nodes.skill_gap_analyzer({**g, "skills": ["Python"]})
    assert s["skill_gaps"] == ["LangGraph"]
    r = nodes.roadmap_generator(
        {
            **g,
            **s,
            "skills": ["Python"],
            "experience": "0",
            "available_time": "5h",
            "duration": "4w",
        }
    )
    assert len(r["phases"]) == 1
    assert r["projects"] == ["Mini Bot"]


def test_missing_api_key_and_upstream_failure_handling(client, auth_a, monkeypatch):
    import app.routes.career as career_route

    monkeypatch.setattr(career_route, "retrieve_context", lambda jd, uid: "Python FastAPI")
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    llm_service.reset_llm_cache()

    res = client.post(
        "/career/analyze",
        json={"job_description": "AI Engineer"},
        headers=auth_a["headers"],
    )
    assert res.status_code == 503
    assert "api key" in res.json()["detail"].lower()

    # Upstream Gemini failure on /roadmap -> 502 without leaking keys
    import app.routes.roadmap as roadmap_route

    monkeypatch.setattr(
        roadmap_route.graph,
        "invoke",
        lambda payload: (_ for _ in ()).throw(RuntimeError("Gemini 500")),
    )
    rm_err = client.post(
        "/roadmap",
        json={"goal": "AI Engineer"},
        headers=auth_a["headers"],
    )
    assert rm_err.status_code == 502


def test_tavily_missing_and_failure(monkeypatch):
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    assert "not configured" in web_search.invoke({"query": "langgraph"}).lower()

    monkeypatch.setenv("TAVILY_API_KEY", "fake-tavily-key")
    import tools.web_search as ws_mod

    class BrokenTavily:
        def __init__(self, api_key):
            pass

        def search(self, **kwargs):
            raise RuntimeError("Network timeout")

    monkeypatch.setattr(ws_mod, "TavilyClient", BrokenTavily)
    msg = web_search.invoke({"query": "langgraph"})
    assert "unavailable" in msg.lower()
    assert "fake-tavily-key" not in msg


def test_database_health_failure(client, monkeypatch):
    import app.main as main_mod

    monkeypatch.setattr(main_mod, "check_db_health", lambda: False)
    res = client.get("/health")
    assert res.status_code == 503
    assert res.json()["status"] == "degraded"
    assert res.json()["database"] == "error"

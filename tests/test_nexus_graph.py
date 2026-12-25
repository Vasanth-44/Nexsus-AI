from types import SimpleNamespace

from langchain_core.messages import AIMessage, HumanMessage

from app.agents import nexus_graph as ng
from app.agents import progress_agent as pa
from app.models.progress import UserProgress
from app.services.llm import LLMConfigurationError


def test_nexus_state_has_messages_field():
    assert "messages" in ng.NexusState.__annotations__
    assert "mmessages" not in ng.NexusState.__annotations__


def test_specialist_nodes_receive_history_and_return_ai_messages(monkeypatch):
    received_histories = {}

    def fake_learning(ui, p, rag, history=""):
        received_histories["learning"] = history
        return "Learning reply"

    def fake_career(ui, p, rag, history=""):
        received_histories["career"] = history
        return "Career reply"

    def fake_roadmap(ui, p, rag, history=""):
        received_histories["roadmap"] = history
        return "Roadmap reply"

    monkeypatch.setattr(ng, "learning_agent", fake_learning)
    monkeypatch.setattr(ng, "career_agent", fake_career)
    monkeypatch.setattr(ng, "roadmap_agent", fake_roadmap)
    monkeypatch.setattr(
        ng,
        "llm",
        SimpleNamespace(invoke=lambda prompt: SimpleNamespace(content="langgraph docs")),
    )
    monkeypatch.setattr(
        ng,
        "research_agent",
        SimpleNamespace(invoke=lambda payload: {"research": "Research reply"}),
    )

    base_state = {
        "user_input": "Follow up question",
        "user_id": "u1",
        "messages": [
            HumanMessage(content="Earlier turn"),
            AIMessage(content="Earlier answer"),
            HumanMessage(content="Follow up question"),
        ],
        "progress": UserProgress(user_id="u1"),
        "rag_context": "",
        "agent_type": "",
        "result": "",
    }

    for node_fn, expected_text in [
        (ng.learning_node, "Learning reply"),
        (ng.career_node, "Career reply"),
        (ng.roadmap_node, "Roadmap reply"),
        (ng.research_node, "Research reply"),
    ]:
        out = node_fn(base_state)
        assert out["result"] == expected_text
        assert len(out["messages"]) == 1
        assert isinstance(out["messages"][0], AIMessage)
        assert out["messages"][0].content == expected_text

    assert "Earlier turn" in received_histories["learning"]
    assert "Earlier turn" in received_histories["career"]
    assert "Earlier turn" in received_histories["roadmap"]


def test_router_node_fallback_and_classification(monkeypatch):
    state = {
        "user_input": "Find recent LangGraph docs",
        "user_id": "u1",
        "messages": [HumanMessage(content="Find recent LangGraph docs")],
    }

    monkeypatch.setattr(
        ng,
        "llm",
        SimpleNamespace(invoke=lambda prompt: SimpleNamespace(content="research")),
    )
    assert ng.router_node(state)["agent_type"] == "research"

    monkeypatch.setattr(
        ng,
        "llm",
        SimpleNamespace(invoke=lambda prompt: SimpleNamespace(content="unknown_category")),
    )
    assert ng.router_node(state)["agent_type"] == "research"

    def raise_transient(prompt):
        raise RuntimeError("Upstream 500")

    monkeypatch.setattr(ng, "llm", SimpleNamespace(invoke=raise_transient))
    assert ng.router_node(state)["agent_type"] == "research"


def test_specialist_node_graceful_fallback_and_config_error(monkeypatch):
    state = {
        "user_input": "Teach me RAG",
        "user_id": "u1",
        "messages": [HumanMessage(content="Teach me RAG")],
        "progress": UserProgress(user_id="u1"),
        "rag_context": "",
    }

    def raise_runtime(*args, **kwargs):
        raise RuntimeError("Transient timeout")

    monkeypatch.setattr(ng, "learning_agent", raise_runtime)
    out = ng.learning_node(state)
    assert "temporary error" in out["result"].lower()
    assert isinstance(out["messages"][0], AIMessage)

    def raise_config(*args, **kwargs):
        raise LLMConfigurationError("Missing API key")

    monkeypatch.setattr(ng, "learning_agent", raise_config)
    try:
        ng.learning_node(state)
        assert False, "Expected LLMConfigurationError to propagate"
    except LLMConfigurationError:
        pass


def test_progress_agent_parsing_and_skip_non_progress(monkeypatch):
    called = False

    def spy_detect(text):
        nonlocal called
        called = True
        return None

    monkeypatch.setattr(ng, "detect_progress_update", spy_detect)
    ng.progress_node({"user_input": "Explain transformer attention", "user_id": "u1"})
    assert called is False

    monkeypatch.setattr(
        pa,
        "llm",
        SimpleNamespace(invoke=lambda prompt: SimpleNamespace(content="skill|Python|150|completed")),
    )
    parsed = pa.detect_progress_update("I finished Python")
    assert parsed is not None
    assert parsed.type == "skill"
    assert parsed.name == "Python"
    assert parsed.progress == 100
    assert parsed.status == "completed"

    monkeypatch.setattr(
        pa,
        "llm",
        SimpleNamespace(invoke=lambda prompt: SimpleNamespace(content="NONE")),
    )
    assert pa.detect_progress_update("What is RAG?") is None

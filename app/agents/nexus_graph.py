from typing import Annotated, TypedDict

from langchain_core.messages import AIMessage, BaseMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from app.agents.career_agent import career_agent
from app.agents.checkpointer import get_checkpointer
from app.agents.learning_agent import learning_agent
from app.agents.progress_agent import detect_progress_update, is_progress_message
from app.agents.research_agent import research_agent
from app.agents.roadmap_agent import roadmap_agent
from app.models.progress import UserProgress
from app.services.llm import LLMConfigurationError, extract_text, llm
from app.services.progress_store import get_progress, update_project, update_skill
from app.services.rag_service import retrieve_context


class NexusState(TypedDict):
    user_input: str
    user_id: str
    messages: Annotated[list[BaseMessage], add_messages]
    progress: UserProgress
    rag_context: str
    agent_type: str
    result: str


def memory_node(state: NexusState):
    progress = get_progress(state["user_id"])
    return {"progress": progress}


def get_conversation_history(state: NexusState) -> str:
    return "\n".join(
        f"{type(message).__name__}: {message.content}"
        for message in state.get("messages", [])
        if hasattr(message, "content")
    )


def progress_node(state: NexusState):
    if not is_progress_message(state["user_input"]):
        return {}

    try:
        update = detect_progress_update(state["user_input"])
    except LLMConfigurationError:
        raise
    except Exception:
        return {}

    if update is None:
        return {}

    if update.type == "skill":
        update_skill(
            user_id=state["user_id"],
            skill=update.name,
            progress=update.progress,
            status=update.status,
        )
    elif update.type == "project":
        update_project(
            user_id=state["user_id"],
            project=update.name,
            progress=update.progress,
            status=update.status,
        )

    return {"progress": get_progress(state["user_id"])}


def _keyword_route_fallback(user_input: str) -> str:
    text = user_input.lower()
    if any(k in text for k in ["latest", "research", "trend", "docs", "documentation", "news"]):
        return "research"
    if any(k in text for k in ["resume", "job", "internship", "interview", "career"]):
        return "career"
    if any(k in text for k in ["learn", "teach", "explain", "study", "concept", "tutorial"]):
        return "learning"
    return "roadmap"


def router_node(state: NexusState):
    user_input = state["user_input"]
    history = get_conversation_history(state)

    prompt = f"""
You are the routing system of NEXUS AI.

Classify the user's request into exactly ONE category:

- research → latest information, current events, documentation,
  recent technologies, web research

- career → jobs, internships, resume, interviews,
  career decisions

- learning → learning a topic, studying, practice,
  concepts, tutorials

- roadmap → creating or updating a roadmap,
  planning what to do next

Previous conversation:
{history}

Current user request:
{user_input}

Return ONLY one word:
research
career
learning
roadmap
"""

    try:
        response = llm.invoke(prompt)
        agent_type = extract_text(response).lower()
    except LLMConfigurationError:
        raise
    except Exception:
        agent_type = _keyword_route_fallback(user_input)

    if agent_type not in ["research", "career", "learning", "roadmap"]:
        agent_type = _keyword_route_fallback(user_input)

    return {"agent_type": agent_type}


def research_node(state: NexusState):
    history = get_conversation_history(state)

    query_prompt = f"""
Convert the user's current request into one clear web-search query.

Previous conversation:
{history}

Relevant uploaded-document context:
{state["rag_context"]}

Current request:
{state["user_input"]}

Return ONLY the search query.
"""

    try:
        query_response = llm.invoke(query_prompt)
        research_query = extract_text(query_response) or state["user_input"]
        research_result = research_agent.invoke({
            "query": research_query,
            "search_results": "",
            "research": "",
        })
        answer = research_result["research"]
    except LLMConfigurationError:
        raise
    except Exception:
        answer = (
            "I could not complete live web research right now due to an upstream error. "
            "Please try again or verify your Gemini and Tavily configuration."
        )

    return {
        "result": answer,
        "messages": [AIMessage(content=answer)],
    }


def _invoke_specialist(agent_fn, state: NexusState, label: str):
    history = get_conversation_history(state)
    try:
        response = agent_fn(
            state["user_input"],
            state["progress"],
            state["rag_context"],
            history,
        )
    except TypeError:
        # Preserve compatibility with 3-arg test stubs/monkeypatches
        response = agent_fn(
            state["user_input"],
            state["progress"],
            state["rag_context"],
        )
    except LLMConfigurationError:
        raise
    except Exception:
        response = (
            f"The {label} agent encountered a temporary error while generating your response. "
            "Please try again shortly."
        )

    return {
        "result": response,
        "messages": [AIMessage(content=response)],
    }


def roadmap_node(state: NexusState):
    return _invoke_specialist(roadmap_agent, state, "roadmap")


def learning_node(state: NexusState):
    return _invoke_specialist(learning_agent, state, "learning")


def career_node(state: NexusState):
    return _invoke_specialist(career_agent, state, "career")


def rag_node(state: NexusState):
    try:
        context = retrieve_context(
            state["user_input"],
            state["user_id"],
        )
    except Exception:
        context = ""
    return {"rag_context": context}


def route_agent(state: NexusState):
    return state["agent_type"]


graph_builder = StateGraph(NexusState)

graph_builder.add_node("memory", memory_node)
graph_builder.add_node("progress", progress_node)
graph_builder.add_node("rag", rag_node)
graph_builder.add_node("router", router_node)
graph_builder.add_node("research", research_node)
graph_builder.add_node("roadmap", roadmap_node)
graph_builder.add_node("learning", learning_node)
graph_builder.add_node("career", career_node)

graph_builder.add_edge(START, "memory")
graph_builder.add_edge("memory", "progress")
graph_builder.add_edge("progress", "rag")
graph_builder.add_edge("rag", "router")

graph_builder.add_conditional_edges(
    "router",
    route_agent,
    {
        "research": "research",
        "roadmap": "roadmap",
        "learning": "learning",
        "career": "career",
    },
)

graph_builder.add_edge("research", END)
graph_builder.add_edge("roadmap", END)
graph_builder.add_edge("learning", END)
graph_builder.add_edge("career", END)

def get_nexus_graph():
    return graph_builder.compile(checkpointer=get_checkpointer())


checkpointer = get_checkpointer()
nexus_graph = graph_builder.compile(checkpointer=checkpointer)

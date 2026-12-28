from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from pydantic import BaseModel, Field

from app.agents.checkpointer import delete_thread_checkpoints
from app.agents.nexus_graph import nexus_graph
from app.services.auth_service import (
    AuthUser,
    get_current_user,
    resolve_authorized_user_id,
)
from app.services.conversation_store import (
    append_message,
    clear_thread_messages,
    create_thread,
    get_thread_messages,
    list_threads,
    update_thread,
)


router = APIRouter()


class NexusRequest(BaseModel):
    user_id: Optional[str] = None
    message: str = Field(..., min_length=1, max_length=16000)
    thread_id: str = "default"


class NexusResponse(BaseModel):
    result: str
    agent_type: str = ""
    thread_id: str = "default"


class HistoryMessage(BaseModel):
    id: str
    role: str
    content: str
    agent_type: str = ""
    createdAt: str


class NexusHistoryResponse(BaseModel):
    user_id: str
    thread_id: str
    messages: List[HistoryMessage]


class ThreadSummary(BaseModel):
    thread_id: str
    user_id: str
    title: str
    is_pinned: bool = False
    is_archived: bool = False
    created_at: str
    updated_at: str
    message_count: int
    last_message: str = ""


class ThreadListResponse(BaseModel):
    user_id: str
    threads: List[ThreadSummary]


class CreateThreadRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=120)
    thread_id: Optional[str] = Field(default=None, max_length=80)


class RenameThreadRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=120)
    is_pinned: Optional[bool] = None
    is_archived: Optional[bool] = None


def _hydrate_prior_messages(user_id: str, thread_id: str) -> List[BaseMessage]:
    stored = get_thread_messages(user_id, thread_id)
    messages: List[BaseMessage] = []
    for item in stored:
        if item["role"] == "assistant":
            messages.append(AIMessage(content=item["content"]))
        else:
            messages.append(HumanMessage(content=item["content"]))
    return messages


@router.post("/ask", response_model=NexusResponse)
def ask_nexus(
    request: NexusRequest,
    current_user: AuthUser = Depends(get_current_user),
):
    effective_user_id = resolve_authorized_user_id(request.user_id, current_user)
    thread_id = (request.thread_id or "default").strip() or "default"
    scoped_thread_id = f"{effective_user_id}:{thread_id}"
    config = {
        "configurable": {
            "thread_id": scoped_thread_id,
        }
    }

    input_messages: List[BaseMessage] = []
    existing_state = nexus_graph.get_state(config)
    has_in_memory_messages = bool(
        existing_state and existing_state.values and existing_state.values.get("messages")
    )
    if not has_in_memory_messages:
        input_messages.extend(_hydrate_prior_messages(effective_user_id, thread_id))

    input_messages.append(HumanMessage(content=request.message))

    result = nexus_graph.invoke(
        {
            "user_id": effective_user_id,
            "user_input": request.message,
            "messages": input_messages,
            "rag_context": "",
            "agent_type": "",
            "result": "",
        },
        config=config,
    )

    agent_type = result.get("agent_type", "")
    answer = result.get("result", "")

    append_message(
        user_id=effective_user_id,
        thread_id=thread_id,
        role="user",
        content=request.message,
    )
    append_message(
        user_id=effective_user_id,
        thread_id=thread_id,
        role="assistant",
        content=answer,
        agent_type=agent_type,
    )

    return {
        "result": answer,
        "agent_type": agent_type,
        "thread_id": thread_id,
    }


@router.get("/threads", response_model=ThreadListResponse)
def get_threads(
    q: Optional[str] = Query(default=None),
    include_archived: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: AuthUser = Depends(get_current_user),
):
    return {
        "user_id": current_user.id,
        "threads": list_threads(
            current_user.id,
            query=q,
            include_archived=include_archived,
            limit=limit,
            offset=offset,
        ),
    }


@router.post("/threads", response_model=ThreadSummary, status_code=status.HTTP_201_CREATED)
def create_new_thread(
    request: CreateThreadRequest,
    current_user: AuthUser = Depends(get_current_user),
):
    return create_thread(
        user_id=current_user.id,
        title=request.title,
        thread_id=request.thread_id,
    )


@router.get("/history/{user_id}/{thread_id}", response_model=NexusHistoryResponse)
def get_nexus_history(
    user_id: str,
    thread_id: str,
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: AuthUser = Depends(get_current_user),
):
    effective_user_id = resolve_authorized_user_id(user_id, current_user)
    return {
        "user_id": effective_user_id,
        "thread_id": thread_id,
        "messages": get_thread_messages(
            effective_user_id, thread_id, limit=limit, offset=offset
        ),
    }


@router.patch("/history/{user_id}/{thread_id}", response_model=ThreadSummary)
def rename_nexus_thread(
    user_id: str,
    thread_id: str,
    request: RenameThreadRequest,
    current_user: AuthUser = Depends(get_current_user),
):
    effective_user_id = resolve_authorized_user_id(user_id, current_user)
    try:
        updated = update_thread(
            effective_user_id,
            thread_id,
            title=request.title,
            is_pinned=request.is_pinned,
            is_archived=request.is_archived,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    return updated


@router.delete("/history/{user_id}/{thread_id}")
def delete_nexus_history(
    user_id: str,
    thread_id: str,
    current_user: AuthUser = Depends(get_current_user),
):
    effective_user_id = resolve_authorized_user_id(user_id, current_user)
    deleted = clear_thread_messages(effective_user_id, thread_id)
    delete_thread_checkpoints(f"{effective_user_id}:{thread_id}")
    return {
        "message": "Conversation history cleared.",
        "deleted": deleted,
    }

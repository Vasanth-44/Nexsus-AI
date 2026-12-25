from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from app.agents.graph import graph
from app.models.schemas import NexusResponse, RoadmapRequest
from app.services.auth_service import AuthUser, get_current_user
from app.services.llm import LLMConfigurationError
from app.services.progress_store import update_skill
from app.services.roadmap_store import (
    delete_roadmap,
    get_roadmap,
    list_roadmaps,
    save_roadmap,
    update_milestone_status,
)

router = APIRouter(
    prefix="/roadmap",
    tags=["Roadmap"],
)


class MilestoneToggleRequest(BaseModel):
    completed: bool
    sync_to_progress: bool = True


class RoadmapListResponse(BaseModel):
    roadmaps: List[NexusResponse]


@router.post("", response_model=NexusResponse)
def generate_roadmap(
    request: RoadmapRequest,
    current_user: AuthUser = Depends(get_current_user),
):
    try:
        result = graph.invoke({
            "goal": request.goal,
            "skills": request.skills,
            "experience": request.experience,
            "available_time": request.available_time,
            "duration": request.duration,
        })
    except LLMConfigurationError:
        raise
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to generate structured roadmap from AI service.",
        )

    saved = save_roadmap(
        user_id=current_user.id,
        goal=result["goal"],
        current_level=result["current_level"],
        skill_gaps=result["skill_gaps"],
        roadmap=result["roadmap"],
        phases=result.get("phases", []),
        projects=result["projects"],
        next_steps=result["next_steps"],
    )
    return NexusResponse(**saved)


@router.get("", response_model=RoadmapListResponse)
def get_user_roadmaps(current_user: AuthUser = Depends(get_current_user)):
    items = list_roadmaps(current_user.id)
    return {"roadmaps": [NexusResponse(**item) for item in items]}


@router.get("/{roadmap_id}", response_model=NexusResponse)
def get_user_roadmap(
    roadmap_id: str,
    current_user: AuthUser = Depends(get_current_user),
):
    item = get_roadmap(current_user.id, roadmap_id)
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Roadmap not found.")
    return NexusResponse(**item)


@router.patch("/{roadmap_id}/milestones/{milestone_id}", response_model=NexusResponse)
def toggle_roadmap_milestone(
    roadmap_id: str,
    milestone_id: str,
    payload: MilestoneToggleRequest,
    current_user: AuthUser = Depends(get_current_user),
):
    updated = update_milestone_status(
        user_id=current_user.id,
        roadmap_id=roadmap_id,
        milestone_id=milestone_id,
        completed=payload.completed,
    )
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Roadmap or milestone not found.",
        )

    if payload.sync_to_progress:
        target_skill = None
        skill_milestones: list[dict] = []
        for phase in updated["phases"]:
            for milestone in phase.get("milestones", []):
                if milestone.get("id") == milestone_id:
                    target_skill = milestone.get("skill_name") or milestone.get("title")
                    break
        if target_skill:
            for phase in updated["phases"]:
                for milestone in phase.get("milestones", []):
                    candidate = milestone.get("skill_name") or milestone.get("title")
                    if candidate == target_skill:
                        skill_milestones.append(milestone)
            total = len(skill_milestones) or 1
            completed_count = sum(1 for m in skill_milestones if m.get("completed"))
            pct = round((completed_count / total) * 100)
            skill_status = (
                "completed" if pct >= 100 else "in_progress" if pct > 0 else "not_started"
            )
            update_skill(
                user_id=current_user.id,
                skill=target_skill,
                progress=pct,
                status=skill_status,
            )

    return NexusResponse(**updated)


@router.delete("/{roadmap_id}")
def remove_user_roadmap(
    roadmap_id: str,
    current_user: AuthUser = Depends(get_current_user),
):
    if not delete_roadmap(current_user.id, roadmap_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Roadmap not found.")
    return {"message": "Roadmap deleted successfully.", "id": roadmap_id}

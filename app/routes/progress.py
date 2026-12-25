from typing import Literal

from fastapi import APIRouter, Depends, Query

from app.models.progress import UserProgress
from app.services.auth_service import (
    AuthUser,
    get_current_user,
    resolve_authorized_user_id,
)
from app.services.progress_store import (
    delete_project,
    delete_skill,
    get_progress,
    update_project,
    update_skill,
)


ProgressStatus = Literal["not_started", "in_progress", "completed"]

router = APIRouter(
    prefix="/progress",
    tags=["Progress"],
)


@router.get("/{user_id}", response_model=UserProgress)
def get_user_progress(
    user_id: str,
    current_user: AuthUser = Depends(get_current_user),
):
    effective_user_id = resolve_authorized_user_id(user_id, current_user)
    return get_progress(effective_user_id)


@router.post("/{user_id}/skill", response_model=UserProgress)
def update_user_skill(
    user_id: str,
    skill: str = Query(..., min_length=1),
    progress: int = Query(..., ge=0, le=100),
    status: ProgressStatus = Query(...),
    current_user: AuthUser = Depends(get_current_user),
):
    effective_user_id = resolve_authorized_user_id(user_id, current_user)
    return update_skill(
        user_id=effective_user_id,
        skill=skill.strip(),
        progress=progress,
        status=status,
    )


@router.delete("/{user_id}/skill", response_model=UserProgress)
def delete_user_skill(
    user_id: str,
    skill: str = Query(..., min_length=1),
    current_user: AuthUser = Depends(get_current_user),
):
    effective_user_id = resolve_authorized_user_id(user_id, current_user)
    return delete_skill(user_id=effective_user_id, skill=skill.strip())


@router.post("/{user_id}/project", response_model=UserProgress)
def update_user_project(
    user_id: str,
    project: str = Query(..., min_length=1),
    progress: int = Query(..., ge=0, le=100),
    status: ProgressStatus = Query(...),
    current_user: AuthUser = Depends(get_current_user),
):
    effective_user_id = resolve_authorized_user_id(user_id, current_user)
    return update_project(
        user_id=effective_user_id,
        project=project.strip(),
        progress=progress,
        status=status,
    )


@router.delete("/{user_id}/project", response_model=UserProgress)
def delete_user_project(
    user_id: str,
    project: str = Query(..., min_length=1),
    current_user: AuthUser = Depends(get_current_user),
):
    effective_user_id = resolve_authorized_user_id(user_id, current_user)
    return delete_project(user_id=effective_user_id, project=project.strip())

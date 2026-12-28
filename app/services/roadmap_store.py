from typing import Dict, List, Optional

from app.db.session import get_db_session
from app.repositories.roadmap_repository import RoadmapRepository


def save_roadmap(
    user_id: str,
    goal: str,
    current_level: str,
    skill_gaps: List[str],
    roadmap: List[str],
    phases: Optional[List[dict]],
    projects: List[str],
    next_steps: List[str],
    roadmap_id: Optional[str] = None,
) -> Dict[str, object]:
    with get_db_session() as session:
        return RoadmapRepository(session).save(
            user_id=user_id,
            goal=goal,
            current_level=current_level,
            skill_gaps=skill_gaps,
            roadmap=roadmap,
            phases=phases,
            projects=projects,
            next_steps=next_steps,
            roadmap_id=roadmap_id,
        )


def list_roadmaps(user_id: str, limit: int = 50, offset: int = 0) -> List[Dict[str, object]]:
    with get_db_session() as session:
        return RoadmapRepository(session).list_for_user(
            user_id=user_id, limit=limit, offset=offset
        )


def get_roadmap(user_id: str, roadmap_id: str) -> Optional[Dict[str, object]]:
    with get_db_session() as session:
        return RoadmapRepository(session).get_for_user(user_id=user_id, roadmap_id=roadmap_id)


def update_milestone_status(
    user_id: str,
    roadmap_id: str,
    milestone_id: str,
    completed: bool,
) -> Optional[Dict[str, object]]:
    with get_db_session() as session:
        return RoadmapRepository(session).update_milestone(
            user_id=user_id,
            roadmap_id=roadmap_id,
            milestone_id=milestone_id,
            completed=completed,
        )


def delete_roadmap(user_id: str, roadmap_id: str) -> bool:
    with get_db_session() as session:
        return RoadmapRepository(session).delete_for_user(user_id=user_id, roadmap_id=roadmap_id)

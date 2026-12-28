from app.db.session import get_db_session
from app.models.progress import UserProgress
from app.repositories.progress_repository import ProgressRepository


def get_progress(user_id: str) -> UserProgress:
    with get_db_session() as session:
        return ProgressRepository(session).get_progress(user_id)


def update_skill(user_id: str, skill: str, progress: int, status: str) -> UserProgress:
    with get_db_session() as session:
        return ProgressRepository(session).upsert_item(
            user_id=user_id,
            item_type="skill",
            item_name=skill,
            progress=progress,
            status=status,
        )


def delete_skill(user_id: str, skill: str) -> UserProgress:
    with get_db_session() as session:
        return ProgressRepository(session).delete_item(
            user_id=user_id, item_type="skill", item_name=skill
        )


def update_project(user_id: str, project: str, progress: int, status: str) -> UserProgress:
    with get_db_session() as session:
        return ProgressRepository(session).upsert_item(
            user_id=user_id,
            item_type="project",
            item_name=project,
            progress=progress,
            status=status,
        )


def delete_project(user_id: str, project: str) -> UserProgress:
    with get_db_session() as session:
        return ProgressRepository(session).delete_item(
            user_id=user_id, item_type="project", item_name=project
        )

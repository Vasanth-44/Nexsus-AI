from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import UserProgressModel, utc_now_iso
from app.models.progress import ProjectProgress, SkillProgress, UserProgress


class ProgressRepository:
    def __init__(self, session: Session):
        self.session = session

    def get_progress(self, user_id: str) -> UserProgress:
        rows = list(
            self.session.scalars(
                select(UserProgressModel)
                .where(UserProgressModel.user_id == user_id)
                .order_by(UserProgressModel.id.asc())
            ).all()
        )
        skills = [
            SkillProgress(skill=row.item_name, progress=row.progress, status=row.status)
            for row in rows
            if row.item_type == "skill"
        ]
        projects = [
            ProjectProgress(project=row.item_name, progress=row.progress, status=row.status)
            for row in rows
            if row.item_type == "project"
        ]
        return UserProgress(user_id=user_id, skills=skills, projects=projects)

    def upsert_item(
        self,
        user_id: str,
        item_type: str,
        item_name: str,
        progress: int,
        status: str,
    ) -> UserProgress:
        now = utc_now_iso()
        existing = self.session.scalar(
            select(UserProgressModel).where(
                UserProgressModel.user_id == user_id,
                UserProgressModel.item_type == item_type,
                UserProgressModel.item_name == item_name,
            )
        )
        if existing is None:
            self.session.add(
                UserProgressModel(
                    user_id=user_id,
                    item_type=item_type,
                    item_name=item_name,
                    progress=progress,
                    status=status,
                    created_at=now,
                    updated_at=now,
                )
            )
        else:
            existing.progress = progress
            existing.status = status
            existing.updated_at = now
        self.session.flush()
        return self.get_progress(user_id)

    def delete_item(self, user_id: str, item_type: str, item_name: str) -> UserProgress:
        self.session.execute(
            delete(UserProgressModel).where(
                UserProgressModel.user_id == user_id,
                UserProgressModel.item_type == item_type,
                UserProgressModel.item_name == item_name,
            )
        )
        self.session.flush()
        return self.get_progress(user_id)

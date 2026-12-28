from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import UserModel, utc_now_iso


class UserRepository:
    def __init__(self, session: Session):
        self.session = session

    def get_by_email(self, email: str) -> Optional[UserModel]:
        normalized = email.strip().lower()
        return self.session.scalar(select(UserModel).where(UserModel.email == normalized))

    def get_by_id(self, user_id: str) -> Optional[UserModel]:
        return self.session.get(UserModel, user_id)

    def create(
        self,
        user_id: str,
        email: str,
        password_hash: str,
        full_name: str = "",
        created_at: Optional[str] = None,
    ) -> UserModel:
        now = created_at or utc_now_iso()
        user = UserModel(
            id=user_id,
            email=email.strip().lower(),
            full_name=full_name.strip(),
            password_hash=password_hash,
            created_at=now,
            updated_at=now,
        )
        self.session.add(user)
        self.session.flush()
        return user

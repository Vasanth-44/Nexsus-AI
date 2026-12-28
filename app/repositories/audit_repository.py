import json
from typing import Optional

from sqlalchemy.orm import Session

from app.db.models import AuditLogModel, utc_now_iso


class AuditRepository:
    def __init__(self, session: Session):
        self.session = session

    def record(
        self,
        action: str,
        resource_type: str,
        resource_id: str = "",
        user_id: Optional[str] = None,
        correlation_id: str = "",
        ip_address: str = "",
        metadata: Optional[dict] = None,
    ) -> None:
        entry = AuditLogModel(
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            correlation_id=correlation_id,
            ip_address=ip_address,
            metadata_json=json.dumps(metadata or {}),
            created_at=utc_now_iso(),
        )
        self.session.add(entry)
        self.session.flush()

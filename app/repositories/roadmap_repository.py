import json
import uuid
from typing import Dict, List, Optional

from sqlalchemy import delete, desc, select
from sqlalchemy.orm import Session

from app.db.models import RoadmapMilestoneModel, RoadmapModel, utc_now_iso


def _ensure_phases(
    roadmap_items: List[str],
    phases: Optional[List[dict]],
    skill_gaps: List[str],
) -> List[dict]:
    if phases:
        return phases
    generated: List[dict] = []
    for idx, step in enumerate(roadmap_items, start=1):
        phase_id = f"phase-{idx}"
        skill_hint = skill_gaps[idx - 1] if idx - 1 < len(skill_gaps) else None
        generated.append(
            {
                "id": phase_id,
                "title": step,
                "duration": "",
                "description": step,
                "resources": [],
                "milestones": [
                    {
                        "id": f"{phase_id}-m1",
                        "title": step,
                        "completed": False,
                        "skill_name": skill_hint,
                    }
                ],
            }
        )
    return generated


class RoadmapRepository:
    def __init__(self, session: Session):
        self.session = session

    def _to_dict(self, model: RoadmapModel) -> Dict[str, object]:
        return {
            "id": model.id,
            "goal": model.goal,
            "current_level": model.current_level,
            "skill_gaps": json.loads(model.skill_gaps_json),
            "roadmap": json.loads(model.roadmap_json),
            "phases": json.loads(model.phases_json),
            "projects": json.loads(model.projects_json),
            "next_steps": json.loads(model.next_steps_json),
            "version": model.version,
            "created_at": model.created_at,
            "updated_at": model.updated_at,
        }

    def save(
        self,
        user_id: str,
        goal: str,
        current_level: str,
        skill_gaps: List[str],
        roadmap: List[str],
        phases: Optional[List[dict]],
        projects: List[str],
        next_steps: List[str],
        roadmap_id: Optional[str] = None,
        created_at: Optional[str] = None,
        updated_at: Optional[str] = None,
    ) -> Dict[str, object]:
        rid = roadmap_id or f"rm_{uuid.uuid4().hex[:16]}"
        now = utc_now_iso()
        c_at = created_at or now
        u_at = updated_at or now
        normalized_phases = _ensure_phases(roadmap, phases, skill_gaps)

        model = RoadmapModel(
            id=rid,
            user_id=user_id,
            goal=goal,
            current_level=current_level,
            skill_gaps_json=json.dumps(skill_gaps),
            roadmap_json=json.dumps(roadmap),
            phases_json=json.dumps(normalized_phases),
            projects_json=json.dumps(projects),
            next_steps_json=json.dumps(next_steps),
            version=1,
            created_at=c_at,
            updated_at=u_at,
        )
        self.session.add(model)

        order_idx = 0
        for phase in normalized_phases:
            phase_id = str(phase.get("id", ""))
            phase_title = str(phase.get("title", ""))
            for m in phase.get("milestones", []):
                order_idx += 1
                self.session.add(
                    RoadmapMilestoneModel(
                        roadmap_id=rid,
                        user_id=user_id,
                        milestone_id=str(m.get("id", f"m-{order_idx}")),
                        phase_id=phase_id,
                        phase_title=phase_title,
                        title=str(m.get("title", "")),
                        completed=bool(m.get("completed", False)),
                        skill_name=m.get("skill_name"),
                        sort_order=order_idx,
                        created_at=c_at,
                        updated_at=u_at,
                    )
                )

        self.session.flush()
        return self._to_dict(model)

    def list_for_user(
        self,
        user_id: str,
        limit: int = 50,
        offset: int = 0,
    ) -> List[Dict[str, object]]:
        stmt = (
            select(RoadmapModel)
            .where(RoadmapModel.user_id == user_id)
            .order_by(desc(RoadmapModel.updated_at))
            .offset(max(0, offset))
            .limit(max(1, min(100, limit)))
        )
        rows = list(self.session.scalars(stmt).all())
        return [self._to_dict(row) for row in rows]

    def get_for_user(self, user_id: str, roadmap_id: str) -> Optional[Dict[str, object]]:
        model = self.session.scalar(
            select(RoadmapModel).where(
                RoadmapModel.id == roadmap_id,
                RoadmapModel.user_id == user_id,
            )
        )
        return self._to_dict(model) if model else None

    def update_milestone(
        self,
        user_id: str,
        roadmap_id: str,
        milestone_id: str,
        completed: bool,
    ) -> Optional[Dict[str, object]]:
        model = self.session.scalar(
            select(RoadmapModel).where(
                RoadmapModel.id == roadmap_id,
                RoadmapModel.user_id == user_id,
            )
        )
        if not model:
            return None

        phases = json.loads(model.phases_json)
        found = False
        for phase in phases:
            for milestone in phase.get("milestones", []):
                if milestone.get("id") == milestone_id:
                    milestone["completed"] = completed
                    found = True
                    break
            if found:
                break

        if not found:
            return None

        now = utc_now_iso()
        model.phases_json = json.dumps(phases)
        model.updated_at = now

        m_row = self.session.scalar(
            select(RoadmapMilestoneModel).where(
                RoadmapMilestoneModel.roadmap_id == roadmap_id,
                RoadmapMilestoneModel.user_id == user_id,
                RoadmapMilestoneModel.milestone_id == milestone_id,
            )
        )
        if m_row is not None:
            m_row.completed = completed
            m_row.updated_at = now

        self.session.flush()
        return self._to_dict(model)

    def delete_for_user(self, user_id: str, roadmap_id: str) -> bool:
        deleted = self.session.execute(
            delete(RoadmapModel).where(
                RoadmapModel.id == roadmap_id,
                RoadmapModel.user_id == user_id,
            )
        ).rowcount
        self.session.flush()
        return bool(deleted and deleted > 0)

import json
import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional

from app.services.database import get_connection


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


def save_roadmap(
    user_id: str,
    goal: str,
    current_level: str,
    skill_gaps: List[str],
    roadmap: List[str],
    phases: Optional[List[dict]],
    projects: List[str],
    next_steps: List[str],
) -> Dict[str, object]:
    roadmap_id = f"rm_{uuid.uuid4().hex[:16]}"
    now = datetime.now(timezone.utc).isoformat()
    normalized_phases = _ensure_phases(roadmap, phases, skill_gaps)

    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO roadmaps (
                id, user_id, goal, current_level, skill_gaps_json,
                roadmap_json, phases_json, projects_json, next_steps_json,
                created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                roadmap_id,
                user_id,
                goal,
                current_level,
                json.dumps(skill_gaps),
                json.dumps(roadmap),
                json.dumps(normalized_phases),
                json.dumps(projects),
                json.dumps(next_steps),
                now,
                now,
            ),
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "id": roadmap_id,
        "goal": goal,
        "current_level": current_level,
        "skill_gaps": skill_gaps,
        "roadmap": roadmap,
        "phases": normalized_phases,
        "projects": projects,
        "next_steps": next_steps,
        "created_at": now,
        "updated_at": now,
    }


def _row_to_roadmap(row: tuple) -> Dict[str, object]:
    return {
        "id": row[0],
        "goal": row[2],
        "current_level": row[3],
        "skill_gaps": json.loads(row[4]),
        "roadmap": json.loads(row[5]),
        "phases": json.loads(row[6]),
        "projects": json.loads(row[7]),
        "next_steps": json.loads(row[8]),
        "created_at": row[9],
        "updated_at": row[10],
    }


def list_roadmaps(user_id: str) -> List[Dict[str, object]]:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id, user_id, goal, current_level, skill_gaps_json,
                   roadmap_json, phases_json, projects_json, next_steps_json,
                   created_at, updated_at
            FROM roadmaps
            WHERE user_id = ?
            ORDER BY updated_at DESC
            """,
            (user_id,),
        )
        rows = cursor.fetchall()
    finally:
        conn.close()

    return [_row_to_roadmap(row) for row in rows]


def get_roadmap(user_id: str, roadmap_id: str) -> Optional[Dict[str, object]]:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id, user_id, goal, current_level, skill_gaps_json,
                   roadmap_json, phases_json, projects_json, next_steps_json,
                   created_at, updated_at
            FROM roadmaps
            WHERE id = ? AND user_id = ?
            """,
            (roadmap_id, user_id),
        )
        row = cursor.fetchone()
    finally:
        conn.close()

    return _row_to_roadmap(row) if row else None


def update_milestone_status(
    user_id: str,
    roadmap_id: str,
    milestone_id: str,
    completed: bool,
) -> Optional[Dict[str, object]]:
    record = get_roadmap(user_id, roadmap_id)
    if not record:
        return None

    phases = record["phases"]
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

    now = datetime.now(timezone.utc).isoformat()
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE roadmaps
            SET phases_json = ?, updated_at = ?
            WHERE id = ? AND user_id = ?
            """,
            (json.dumps(phases), now, roadmap_id, user_id),
        )
        conn.commit()
    finally:
        conn.close()

    record["phases"] = phases
    record["updated_at"] = now
    return record


def delete_roadmap(user_id: str, roadmap_id: str) -> bool:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "DELETE FROM roadmaps WHERE id = ? AND user_id = ?",
            (roadmap_id, user_id),
        )
        deleted = cursor.rowcount > 0
        conn.commit()
        return deleted
    finally:
        conn.close()

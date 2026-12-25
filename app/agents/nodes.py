from app.models.schemas import GoalAnalysis, Roadmap, RoadmapMilestone, RoadmapPhase, SkillGapAnalysis
from app.services.llm import get_structured_llm


def goal_analyzer(state):
    prompt = f"""
    Analyze the user's career goal.

    Goal: {state["goal"]}
    Experience: {state["experience"]}

    Determine:
    1. The target career
    2. The user's current level
    """

    goal_llm = get_structured_llm(GoalAnalysis)
    result = goal_llm.invoke(prompt)

    return {
        "goal": result.goal,
        "current_level": result.current_level,
    }


def skill_gap_analyzer(state):
    prompt = f"""
    Analyze the skill gaps for this user.

    Goal: {state["goal"]}
    Current Level: {state["current_level"]}
    Current Skills: {state["skills"]}

    Return only the important skills the user needs to learn.
    """

    structured_llm = get_structured_llm(SkillGapAnalysis)
    result = structured_llm.invoke(prompt)

    return {
        "skill_gaps": result.skill_gaps,
    }


def _normalize_phases(result: Roadmap) -> list[dict]:
    if result.phases:
        normalized: list[dict] = []
        for p_idx, phase in enumerate(result.phases, start=1):
            phase_id = phase.id.strip() if phase.id else f"phase-{p_idx}"
            milestones = [
                {
                    "id": m.id.strip() if m.id else f"{phase_id}-m{m_idx}",
                    "title": m.title,
                    "completed": bool(m.completed),
                    "skill_name": m.skill_name,
                }
                for m_idx, m in enumerate(phase.milestones, start=1)
            ]
            normalized.append(
                {
                    "id": phase_id,
                    "title": phase.title,
                    "duration": phase.duration,
                    "description": phase.description,
                    "resources": list(phase.resources),
                    "milestones": milestones,
                }
            )
        return normalized

    # Fallback: construct structured phases from flat roadmap items if LLM omitted phases
    fallback_phases: list[dict] = []
    for idx, step in enumerate(result.roadmap, start=1):
        phase_id = f"phase-{idx}"
        skill_hint = result.skill_gaps[idx - 1] if idx - 1 < len(result.skill_gaps) else None
        fallback_phases.append(
            {
                "id": phase_id,
                "title": step,
                "duration": state_duration_fallback(result),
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
    return fallback_phases


def state_duration_fallback(result: Roadmap) -> str:
    return ""


def roadmap_generator(state):
    prompt = f"""
    Create a personalized structured learning roadmap.

    Goal: {state["goal"]}
    Current Skills: {state["skills"]}
    Experience: {state["experience"]}
    Available Time: {state["available_time"]}
    Duration: {state["duration"]}
    Skill Gaps: {state["skill_gaps"]}

    Return:
    - roadmap: concise summary strings per phase
    - phases: 3 to 5 structured phases, each with unique id (e.g. "phase-1"), title, duration,
      description, recommended resources, and 2 to 4 concrete milestones (each with unique id,
      title, completed=false, and optional skill_name matching the primary skill)
    - projects: practical portfolio projects to build
    - next_steps: immediate actionable next steps
    """

    structured_llm = get_structured_llm(Roadmap)
    result = structured_llm.invoke(prompt)
    phases = _normalize_phases(result)
    flat_roadmap = list(result.roadmap) if result.roadmap else [p["title"] for p in phases]

    return {
        "roadmap": flat_roadmap,
        "phases": phases,
        "projects": result.projects,
        "next_steps": result.next_steps,
    }

from app.models.progress import ProgressUpdate
from app.services.llm import extract_text, llm

VALID_TYPES = {"skill", "project"}
VALID_STATUSES = {"not_started", "in_progress", "completed"}


def is_progress_message(user_input: str) -> bool:
    keywords = [
        "finished",
        "completed",
        "complete",
        "learned",
        "mastered",
        "done with",
        "finished with",
        "progress",
        "percent",
        "%",
        "halfway",
        "started",
    ]

    text = user_input.lower()
    return any(keyword in text for keyword in keywords)


def detect_progress_update(user_input: str):
    prompt = f"""
You are the Progress Tracking Agent of NEXUS AI.

Determine whether the user is reporting progress on a skill or project.

User message:
{user_input}

If the user is NOT reporting progress, return exactly:

NONE

If the user IS reporting progress, return exactly in this format:

type|name|progress|status

Rules:

type must be either:
skill
project

progress must be a number from 0 to 100.

status must be one of:
not_started
in_progress
completed

Examples:

User: I finished Python
skill|Python|100|completed

User: I'm halfway through React
skill|React|50|in_progress

User: I completed my NEXUS AI project
project|NEXUS AI|100|completed

User: What should I learn next?
NONE
"""

    response = llm.invoke(prompt)
    result = extract_text(response)

    if result.upper() == "NONE":
        return None

    try:
        update_type, name, progress_raw, status = result.split("|", 3)
        clean_type = update_type.strip().lower()
        clean_name = name.strip()
        clean_status = status.strip().lower()
        clean_progress = max(0, min(100, int(progress_raw.strip())))

        if clean_type not in VALID_TYPES or not clean_name:
            return None

        if clean_status not in VALID_STATUSES:
            clean_status = (
                "completed"
                if clean_progress >= 100
                else "in_progress"
                if clean_progress > 0
                else "not_started"
            )

        return ProgressUpdate(
            type=clean_type,
            name=clean_name,
            progress=clean_progress,
            status=clean_status,
        )
    except Exception:
        return None

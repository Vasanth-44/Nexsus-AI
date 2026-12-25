from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.agents.career_analyzer import analyze_career
from app.models.schemas import CareerAnalysis
from app.services.auth_service import (
    AuthUser,
    get_current_user,
    resolve_authorized_user_id,
)
from app.services.llm import LLMConfigurationError
from app.services.rag_service import retrieve_context


router = APIRouter(
    prefix="/career",
    tags=["Career"],
)


class CareerAnalysisRequest(BaseModel):
    user_id: Optional[str] = None
    job_description: str = Field(..., min_length=1)


class CareerAnalysisResponse(BaseModel):
    result: CareerAnalysis


@router.post("/analyze", response_model=CareerAnalysisResponse)
def career_analysis(
    request: CareerAnalysisRequest,
    current_user: AuthUser = Depends(get_current_user),
):
    effective_user_id = resolve_authorized_user_id(request.user_id, current_user)

    try:
        resume_context = retrieve_context(
            request.job_description,
            effective_user_id,
        )
    except Exception:
        resume_context = ""

    try:
        result = analyze_career(
            request.job_description,
            resume_context,
        )
    except LLMConfigurationError:
        raise
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Career analysis failed due to an upstream AI error.",
        )

    return {"result": result}

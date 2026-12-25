from typing import List, Optional
from pydantic import BaseModel, Field


class UserInput(BaseModel):
    goal: str
    skills: list[str]
    experience: str
    available_time: str
    duration: str


class RoadmapMilestone(BaseModel):
    id: str
    title: str
    completed: bool = False
    skill_name: Optional[str] = None


class RoadmapPhase(BaseModel):
    id: str
    title: str
    duration: str = ""
    description: str = ""
    resources: List[str] = Field(default_factory=list)
    milestones: List[RoadmapMilestone] = Field(default_factory=list)


class Roadmap(BaseModel):
    goal: str
    current_level: str
    skill_gaps: list[str]
    roadmap: list[str]
    phases: List[RoadmapPhase] = Field(default_factory=list)
    projects: list[str]
    next_steps: list[str]


class GoalAnalysis(BaseModel):
    goal: str
    current_level: str


class SkillGapAnalysis(BaseModel):
    skill_gaps: list[str]


class RoadmapRequest(BaseModel):
    goal: str = Field(..., min_length=2)
    skills: list[str] = Field(default_factory=list)
    experience: str = ""
    available_time: str = ""
    duration: str = ""


class NexusResponse(BaseModel):
    id: Optional[str] = None
    goal: str
    current_level: str
    skill_gaps: list[str]
    roadmap: list[str]
    phases: List[RoadmapPhase] = Field(default_factory=list)
    projects: list[str]
    next_steps: list[str]
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class CareerAnalysis(BaseModel):
    match_score: int = Field(ge=0, le=100)
    strong_matches: List[str] = Field(default_factory=list)
    missing_skills: List[str] = Field(default_factory=list)
    resume_gaps: List[str] = Field(default_factory=list)
    recommended_projects: List[str] = Field(default_factory=list)
    interview_topics: List[str] = Field(default_factory=list)
    action_plan: List[str] = Field(default_factory=list)

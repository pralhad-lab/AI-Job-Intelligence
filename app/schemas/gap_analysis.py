"""Schemas for role-specific skill-gap analysis and recommendations."""

from pydantic import BaseModel, Field


class SkillGapRequest(BaseModel):
    profile_id: int = Field(gt=0)
    search_run_id: int = Field(gt=0)


class GapSkillResponse(BaseModel):
    name: str
    canonical_name: str
    category: str | None
    demand_percentage: float
    jobs_count: int
    priority: str


class RecommendationResponse(GapSkillResponse):
    learning_order: int
    explanation: str
    practice_direction: str


class SkillGapResponse(BaseModel):
    profile_id: int
    search_run_id: int
    target_role: str
    market_skill_count: int
    user_skill_count: int
    match_percentage: float
    matched_skills: list[GapSkillResponse]
    missing_skills: list[GapSkillResponse]
    recommendations: list[RecommendationResponse]
    recommendation_mode: str

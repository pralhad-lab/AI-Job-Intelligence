"""Response schemas for job-market analytics."""

from pydantic import BaseModel


class SkillDemandResponse(BaseModel):
    name: str
    canonical_name: str
    category: str | None
    jobs_count: int
    demand_percentage: float
    required_count: int
    preferred_count: int


class NameCountResponse(BaseModel):
    name: str
    jobs_count: int


class SkillsAnalysisResponse(BaseModel):
    search_run_id: int | None
    total_jobs_analyzed: int
    total_unique_skills: int
    skills: list[SkillDemandResponse]


class MarketOverviewResponse(BaseModel):
    search_run_id: int | None
    total_jobs: int
    unique_companies: int
    unique_locations: int
    unique_skills: int
    most_demanded_skills: list[SkillDemandResponse]
    top_companies: list[NameCountResponse]
    top_locations: list[NameCountResponse]

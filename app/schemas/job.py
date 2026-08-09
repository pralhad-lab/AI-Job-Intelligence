"""Request and response schemas for job discovery."""

from datetime import datetime

from pydantic import BaseModel, Field


class JobSearchRequest(BaseModel):
    """Input accepted for a role-based job search."""

    role: str = Field(min_length=2, max_length=200, examples=["Python Developer Fresher"])
    num_results: int = Field(default=10, ge=1, le=20)


class SavedJobResponse(BaseModel):
    id: int
    title: str | None
    company: str | None
    location: str | None
    source_url: str
    source_domain: str | None
    description_preview: str | None
    experience_min_years: int | None
    experience_max_years: int | None
    skills: list[str]


class JobSearchResponse(BaseModel):
    search_run_id: int
    query: str
    total_results_received: int
    jobs_saved: int
    duplicates_skipped: int
    jobs: list[SavedJobResponse]
    completed_at: datetime


class ReprocessJobsRequest(BaseModel):
    """Optional list of job IDs; omit it to process every stored job."""

    job_ids: list[int] | None = Field(default=None, max_length=200)


class ReprocessJobsResponse(BaseModel):
    processed_jobs: int

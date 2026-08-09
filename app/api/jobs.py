"""Routes for discovering and saving job pages."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.job import (
    JobSearchRequest,
    JobSearchResponse,
    ReprocessJobsRequest,
    ReprocessJobsResponse,
    SavedJobResponse,
)
from app.services.exa_service import ExaConfigurationError, ExaSearchError
from app.services.job_service import make_search_completed_at, process_stored_jobs, run_job_search

router = APIRouter(prefix="/api/jobs", tags=["Jobs"])


@router.post("/search", response_model=JobSearchResponse, status_code=status.HTTP_201_CREATED)
def search_jobs(payload: JobSearchRequest, database_session: Session = Depends(get_db)) -> JobSearchResponse:
    """Search Exa for a role, retrieve available page content, and save unique results."""

    try:
        search_run, jobs, received_count, duplicate_count = run_job_search(
            database_session, payload.role.strip(), payload.num_results
        )
    except ExaConfigurationError as error:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(error)) from error
    except ExaSearchError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Job search provider is unavailable. Please try again shortly.",
        ) from error

    return JobSearchResponse(
        search_run_id=search_run.id,
        query=search_run.query,
        total_results_received=received_count,
        jobs_saved=len(jobs),
        duplicates_skipped=duplicate_count,
        jobs=[
            SavedJobResponse(
                id=job.id,
                title=job.title,
                company=job.company,
                location=job.location,
                source_url=job.source_url,
                source_domain=job.source_domain,
                description_preview=(job.description[:220] + "…") if job.description and len(job.description) > 220 else job.description,
                experience_min_years=job.experience_min_years,
                experience_max_years=job.experience_max_years,
                skills=sorted({relationship.skill.name for relationship in job.job_skills}),
            )
            for job in jobs
        ],
        completed_at=make_search_completed_at(),
    )


@router.post("/process", response_model=ReprocessJobsResponse)
def process_jobs(payload: ReprocessJobsRequest, database_session: Session = Depends(get_db)) -> ReprocessJobsResponse:
    """Extract or refresh structured data for stored jobs without calling Exa."""

    return ReprocessJobsResponse(processed_jobs=process_stored_jobs(database_session, payload.job_ids))

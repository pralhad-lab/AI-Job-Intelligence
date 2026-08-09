"""Coordinates Exa discovery with SQLite persistence."""

from datetime import UTC, datetime
from urllib.parse import urlsplit

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.job import Job
from app.models.search import SearchRun
from app.models.skill import JobSkill, Skill
from app.repositories.job_repository import get_job_by_source_url
from app.services.exa_service import ExaService
from app.services.extraction_service import ExtractionService
from app.services.job_quality import JobQualityService
from app.utils.deduplication import normalize_url
from app.utils.normalization import load_skill_taxonomy


def run_job_search(database_session: Session, role: str, num_results: int) -> tuple[SearchRun, list[Job], int, int]:
    """Search Exa, store newly found jobs, and return summary counts."""

    search_run = SearchRun(query=role, status="running")
    database_session.add(search_run)
    database_session.commit()
    database_session.refresh(search_run)

    try:
        results = ExaService().search_jobs(role=role, num_results=num_results)
        filtered_results = JobQualityService().rank_and_filter(results)
        saved_jobs, duplicate_count = _store_results(database_session, search_run, filtered_results)
        search_run.result_count = len(filtered_results)
        search_run.status = "completed"
        database_session.commit()
        return search_run, saved_jobs, len(results), duplicate_count
    except Exception:
        database_session.rollback()
        search_run = database_session.get(SearchRun, search_run.id)
        if search_run:
            search_run.status = "failed"
            database_session.commit()
        raise


def _store_results(
    database_session: Session, search_run: SearchRun, results: list[dict[str, object]]
) -> tuple[list[Job], int]:
    """Persist unique Exa results and link every result to this search run."""

    saved_jobs: list[Job] = []
    duplicate_count = 0
    seen_urls: set[str] = set()

    for result in results:
        raw_url = result.get("url")
        if not isinstance(raw_url, str) or not raw_url.strip():
            continue
        source_url = normalize_url(raw_url)
        if source_url in seen_urls:
            duplicate_count += 1
            continue
        seen_urls.add(source_url)

        existing_job = get_job_by_source_url(database_session, source_url)
        if existing_job:
            existing_job.search_runs.append(search_run)
            duplicate_count += 1
            continue

        text = _as_text(result.get("text"))
        highlights = _as_text(result.get("highlights"))
        job = Job(
            source_url=source_url,
            source_domain=urlsplit(source_url).netloc or None,
            external_id=_as_text(result.get("id")),
            title=_as_text(result.get("title")),
            description=text or highlights,
        )
        job.search_runs.append(search_run)
        database_session.add(job)
        saved_jobs.append(job)

        database_session.flush()
    for job in saved_jobs:
        extract_and_persist_job(database_session, job)
    return saved_jobs, duplicate_count


def _as_text(value: object) -> str | None:
    if isinstance(value, str):
        return value.strip() or None
    if isinstance(value, list):
        strings = [item.strip() for item in value if isinstance(item, str) and item.strip()]
        return "\n".join(strings) or None
    return None


def extract_and_persist_job(database_session: Session, job: Job) -> Job:
    """Extract structured fields and replace this job's skill associations."""

    extracted = ExtractionService().extract(job.description, existing_title=job.title)
    job.title = extracted.title
    job.company = extracted.company
    job.location = extracted.location
    job.employment_type = extracted.employment_type
    job.experience_min_years = extracted.experience_min_years
    job.experience_max_years = extracted.experience_max_years
    job.qualifications = extracted.qualifications

    database_session.execute(delete(JobSkill).where(JobSkill.job_id == job.id))
    for detected_skill in extracted.skills or []:
        skill = _get_or_create_skill(database_session, detected_skill.canonical)
        database_session.add(
            JobSkill(
                job_id=job.id,
                skill_id=skill.id,
                confidence=detected_skill.confidence,
                is_required=detected_skill.is_required,
            )
        )
    database_session.flush()
    return job


def process_stored_jobs(database_session: Session, job_ids: list[int] | None = None) -> int:
    """Process all stored jobs, or only the supplied IDs, without contacting Exa."""

    statement = select(Job)
    if job_ids:
        statement = statement.where(Job.id.in_(job_ids))
    jobs = list(database_session.scalars(statement))
    for job in jobs:
        extract_and_persist_job(database_session, job)
    database_session.commit()
    return len(jobs)


def _get_or_create_skill(database_session: Session, canonical: str) -> Skill:
    skill = database_session.scalar(select(Skill).where(Skill.normalized_name == canonical))
    if skill:
        return skill
    taxonomy_entry = load_skill_taxonomy()[canonical]
    skill = Skill(
        name=str(taxonomy_entry["name"]),
        normalized_name=canonical,
        category=str(taxonomy_entry["category"]),
        aliases=list(taxonomy_entry["aliases"]),
    )
    database_session.add(skill)
    database_session.flush()
    return skill


def make_search_completed_at() -> datetime:
    """Return a UTC timestamp for the API response."""

    return datetime.now(UTC)

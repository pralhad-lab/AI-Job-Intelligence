"""Database queries used by job discovery services."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.job import Job


def get_job_by_source_url(database_session: Session, source_url: str) -> Job | None:
    """Return an existing job with the same source URL, if one exists."""

    statement = select(Job).where(Job.source_url == source_url)
    return database_session.scalar(statement)

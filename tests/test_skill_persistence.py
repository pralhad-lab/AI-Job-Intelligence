"""Tests for persisting extracted skills and job-skill relationships."""

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.database import Base
import app.models
from app.models.job import Job
from app.models.skill import JobSkill, Skill
from app.services.job_service import extract_and_persist_job


def test_extraction_persists_one_canonical_skill_and_relationship() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        job = Job(source_url="https://example.com/jobs/1", description="Python and python3 are required.")
        session.add(job)
        session.commit()

        extract_and_persist_job(session, job)
        session.commit()

        skills = list(session.scalars(select(Skill)))
        links = list(session.scalars(select(JobSkill)))
        assert len(skills) == 1
        assert skills[0].normalized_name == "python"
        assert len(links) == 1
        assert links[0].is_required is True

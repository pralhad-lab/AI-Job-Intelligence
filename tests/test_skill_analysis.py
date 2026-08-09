"""Tests for distinct-job skill demand and search-run analytics."""

from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
import pytest

from app.database import Base
import app.models
from app.models.job import Job
from app.models.search import SearchRun
from app.models.skill import JobSkill, Skill
from app.services.skill_analysis import SkillAnalysisService


def _seed_database(session: Session) -> tuple[SearchRun, SearchRun]:
    first_run = SearchRun(query="Python Developer Fresher", status="completed")
    second_run = SearchRun(query="Java Developer", status="completed")
    python = Skill(name="Python", normalized_name="python", category="Programming languages")
    react = Skill(name="React", normalized_name="react", category="Web frameworks")
    session.add_all([first_run, second_run, python, react])
    session.flush()

    first = Job(search_run_id=first_run.id, source_url="https://example.com/1", company="Acme", location="Bengaluru")
    second = Job(search_run_id=first_run.id, source_url="https://example.com/2", company="Acme", location="Pune")
    third = Job(search_run_id=second_run.id, source_url="https://example.com/3", company="Other", location="Delhi")
    session.add_all([first, second, third])
    session.flush()
    session.add_all([
        JobSkill(job_id=first.id, skill_id=python.id, is_required=True, confidence=0.95),
        JobSkill(job_id=first.id, skill_id=react.id, is_required=False, confidence=0.95),
        JobSkill(job_id=second.id, skill_id=python.id, is_required=None, confidence=0.8),
        JobSkill(job_id=third.id, skill_id=react.id, is_required=True, confidence=0.95),
    ])
    session.commit()
    return first_run, second_run


def test_skill_demand_uses_distinct_jobs_and_search_run_filter() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        first_run, _ = _seed_database(session)
        total_jobs, skills = SkillAnalysisService().get_skill_demand(session, first_run.id)
        demand = {item.canonical_name: item for item in skills}

        assert total_jobs == 2
        assert demand["python"].jobs_count == 2
        assert demand["python"].demand_percentage == 100.0
        assert demand["python"].required_count == 1
        assert demand["python"].preferred_count == 0
        assert demand["react"].jobs_count == 1
        assert demand["react"].demand_percentage == 50.0
        assert demand["react"].preferred_count == 1


def test_market_overview_counts_unique_companies_locations_and_empty_data() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        first_run, _ = _seed_database(session)
        overview = SkillAnalysisService().get_market_overview(session, first_run.id)
        empty_overview = SkillAnalysisService().get_market_overview(session, 9999)

        assert overview.total_jobs == 2
        assert overview.unique_companies == 1
        assert overview.unique_locations == 2
        assert overview.unique_skills == 2
        assert overview.top_companies == [("Acme", 2)]
        assert empty_overview.total_jobs == 0
        assert empty_overview.most_demanded_skills == []


def test_duplicate_job_skill_relationship_is_rejected_by_the_database() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        first_run, _ = _seed_database(session)
        first_job = session.query(Job).filter_by(search_run_id=first_run.id).first()
        python = session.query(Skill).filter_by(normalized_name="python").one()
        session.add(JobSkill(job_id=first_job.id, skill_id=python.id, confidence=0.8))

        with pytest.raises(IntegrityError):
            session.commit()

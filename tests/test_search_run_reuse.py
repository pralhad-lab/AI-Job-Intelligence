"""Regression coverage for reusing saved jobs across repeated searches."""

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.database import Base
import app.models
from app.models.job import Job
from app.models.profile import UserProfile
from app.models.skill import Skill, UserSkill
from app.services.gap_analysis import GapAnalysisService
from app.services.job_service import run_job_search
from app.services.skill_analysis import SkillAnalysisService


class NoLLM:
    def generate(self, **_: object) -> None:
        return None


def test_repeated_search_reuses_job_and_links_both_search_runs(monkeypatch) -> None:
    result = {
        "url": "https://jobs.example.com/openings/python-developer",
        "title": "Python Developer",
        "text": "Company: Acme\nLocation: Bengaluru\nRequirements: Python and FastAPI.",
    }

    class FakeExaService:
        def search_jobs(self, role: str, num_results: int) -> list[dict[str, object]]:
            return [dict(result)]

    monkeypatch.setattr("app.services.job_service.ExaService", FakeExaService)
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        first_run, first_jobs, first_received, first_duplicates = run_job_search(session, "Python Developer", 1)
        second_run, second_jobs, second_received, second_duplicates = run_job_search(session, "Python Developer", 1)

        jobs = list(session.scalars(select(Job)))
        assert first_received == second_received == 1
        assert first_duplicates == 0
        assert second_duplicates == 1
        assert len(first_jobs) == 1
        assert second_jobs == []
        assert len(jobs) == 1
        assert {run.id for run in jobs[0].search_runs} == {first_run.id, second_run.id}

        first_total, first_demand = SkillAnalysisService().get_skill_demand(session, first_run.id)
        second_total, second_demand = SkillAnalysisService().get_skill_demand(session, second_run.id)
        assert first_total == second_total == 1
        assert {item.canonical_name for item in first_demand} == {item.canonical_name for item in second_demand} == {"python", "fastapi"}

        profile = UserProfile(name="Asha", target_role="Python Developer")
        session.add(profile)
        session.flush()
        python = session.scalar(select(Skill).where(Skill.normalized_name == "python"))
        session.add(UserSkill(profile_id=profile.id, skill_id=python.id, source="manual"))
        session.commit()

        first_gap = GapAnalysisService(NoLLM()).analyze(session, profile.id, first_run.id)
        second_gap = GapAnalysisService(NoLLM()).analyze(session, profile.id, second_run.id)
        assert first_gap.match_percentage == second_gap.match_percentage == 50.0
        assert [skill.canonical_name for skill in first_gap.missing_skills] == ["fastapi"]
        assert [skill.canonical_name for skill in second_gap.missing_skills] == ["fastapi"]

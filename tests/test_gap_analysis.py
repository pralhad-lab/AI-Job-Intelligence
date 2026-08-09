"""Tests for deterministic, role-specific skill-gap analysis."""

import json

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.config import settings
import app.models
from app.models.job import Job
from app.models.profile import UserProfile
from app.models.search import SearchRun
from app.models.skill import JobSkill, Skill, UserSkill
from app.services.gap_analysis import GapAnalysisService, GapAnalysisValidationError
from app.services.recommendation_service import RecommendationService


class NoLLM:
    def generate(self, **_: object) -> None:
        return None


def _session() -> Session:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    return Session(engine)


def _seed(session: Session, profile_skill_names: list[str]) -> tuple[UserProfile, SearchRun]:
    profile = UserProfile(name="Asha", target_role="Python Developer")
    run = SearchRun(query="Python Developer Fresher", status="completed")
    python = Skill(name="Python", normalized_name="python", category="Programming languages")
    fastapi = Skill(name="FastAPI", normalized_name="fastapi", category="Backend frameworks")
    docker = Skill(name="Docker", normalized_name="docker", category="DevOps")
    git = Skill(name="Git", normalized_name="git", category="Tools")
    session.add_all([profile, run, python, fastapi, docker, git])
    session.flush()
    skills = {item.normalized_name: item for item in (python, fastapi, docker, git)}
    for name in profile_skill_names:
        session.add(UserSkill(profile_id=profile.id, skill_id=skills[name].id, source="manual"))
    jobs = [Job(search_run_id=run.id, source_url=f"https://example.com/{number}") for number in range(1, 5)]
    session.add_all(jobs)
    session.flush()
    for job in jobs:
        session.add(JobSkill(job_id=job.id, skill_id=python.id, confidence=0.95, is_required=True))
    for job in jobs[:2]:
        session.add(JobSkill(job_id=job.id, skill_id=fastapi.id, confidence=0.8, is_required=True))
    session.add(JobSkill(job_id=jobs[0].id, skill_id=docker.id, confidence=0.8, is_required=None))
    session.commit()
    return profile, run


def test_partial_match_calculates_percentage_and_ranks_missing_skills() -> None:
    with _session() as session:
        profile, run = _seed(session, ["python"])
        result = GapAnalysisService(NoLLM()).analyze(session, profile.id, run.id)

        assert result.match_percentage == 33.3
        assert [item.canonical_name for item in result.matched_skills] == ["python"]
        assert [item.canonical_name for item in result.missing_skills] == ["fastapi", "docker"]
        assert [item.priority for item in result.missing_skills] == ["High", "Medium"]
        assert result.recommendation_mode == "deterministic"


def test_complete_and_no_match_cases() -> None:
    with _session() as session:
        complete_profile, run = _seed(session, ["python", "fastapi", "docker"])
        complete = GapAnalysisService(NoLLM()).analyze(session, complete_profile.id, run.id)
        assert complete.match_percentage == 100.0
        assert complete.missing_skills == []

    with _session() as session:
        no_match_profile, run = _seed(session, ["git"])
        no_match = GapAnalysisService(NoLLM()).analyze(session, no_match_profile.id, run.id)
        assert no_match.match_percentage == 0.0
        assert len(no_match.matched_skills) == 0
        assert len(no_match.missing_skills) == 3


def test_no_market_skills_and_validation_errors() -> None:
    with _session() as session:
        profile = UserProfile(target_role="Python Developer")
        run = SearchRun(query="Python Developer", status="completed")
        python = Skill(name="Python", normalized_name="python")
        session.add_all([profile, run, python])
        session.flush()
        session.add(UserSkill(profile_id=profile.id, skill_id=python.id, source="manual"))
        session.add(Job(search_run_id=run.id, source_url="https://example.com/no-skills"))
        session.commit()

        result = GapAnalysisService(NoLLM()).analyze(session, profile.id, run.id)
        assert result.market_skill_count == 0
        assert result.match_percentage == 0.0
        assert result.recommendations == []
        with pytest.raises(GapAnalysisValidationError, match="Profile not found"):
            GapAnalysisService(NoLLM()).analyze(session, 999, run.id)
        with pytest.raises(GapAnalysisValidationError, match="Search run not found"):
            GapAnalysisService(NoLLM()).analyze(session, profile.id, 999)
        empty_profile = UserProfile(target_role="Python Developer")
        session.add(empty_profile)
        session.commit()
        with pytest.raises(GapAnalysisValidationError, match="Add at least one profile skill"):
            GapAnalysisService(NoLLM()).analyze(session, empty_profile.id, run.id)


def test_priority_thresholds_are_transparent() -> None:
    assert GapAnalysisService.priority_for_demand(50) == "High"
    assert GapAnalysisService.priority_for_demand(25) == "Medium"
    assert GapAnalysisService.priority_for_demand(24.9) == "Low"


def test_llm_invalid_json_and_output_validation_are_rejected() -> None:
    permitted = {"fastapi"}
    assert RecommendationService._validate_response("not json", permitted) is None
    assert RecommendationService._validate_response(
        json.dumps({"recommendations": [{"canonical_name": "invented", "explanation": "x", "practice_direction": "y"}]}),
        permitted,
    ) is None
    valid = RecommendationService._validate_response(
        json.dumps({"recommendations": [{"canonical_name": "fastapi", "explanation": "Useful backend framework.", "practice_direction": "Build an API."}]}),
        permitted,
    )
    assert valid is not None
    assert valid["fastapi"].practice_direction == "Build an API."


def test_llm_failure_returns_none_for_deterministic_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    class BrokenClient:
        def __init__(self, **_: object) -> None:
            raise RuntimeError("offline")

    monkeypatch.setattr(settings, "llm_api_key", "test-key")
    monkeypatch.setattr(settings, "llm_model", "test-model")
    monkeypatch.setattr("app.services.recommendation_service.OpenAI", BrokenClient)
    result = RecommendationService().generate("Python Developer", ["python"], [{"canonical_name": "fastapi"}])

    assert result is None

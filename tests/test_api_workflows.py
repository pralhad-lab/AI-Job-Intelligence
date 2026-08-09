"""Compact API-level coverage for the demonstrable job-intelligence workflow."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.database import Base, get_db
import app.models
from app.main import app
from app.models.job import Job
from app.models.search_run_job import SearchRunJob
from app.services.exa_service import ExaConfigurationError, ExaSearchError, ExaService


@pytest.fixture
def api_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(autoflush=False, bind=engine)

    def override_get_db():
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client, session_factory
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def test_demo_workflow_including_repeated_search(api_client, monkeypatch: pytest.MonkeyPatch) -> None:
    client, session_factory = api_client
    monkeypatch.setattr(settings, "llm_api_key", None)
    monkeypatch.setattr(settings, "llm_model", None)

    class FakeExaService:
        def search_jobs(self, role: str, num_results: int) -> list[dict[str, object]]:
            return [
                {
                    "url": "https://jobs.example.com/openings/python-developer",
                    "title": "Python Developer",
                    "text": "Company: Example Labs\nLocation: Bengaluru\nRequirements: Python and FastAPI.",
                }
            ]

    monkeypatch.setattr("app.services.job_service.ExaService", FakeExaService)

    profile = client.post("/api/profiles", json={"name": "Asha", "target_role": "Python Developer"})
    assert profile.status_code == 201
    profile_id = profile.json()["id"]

    added_skills = client.post(f"/api/profiles/{profile_id}/skills", json={"skills": ["Python", "Unknown Tool"]})
    assert added_skills.status_code == 200
    assert added_skills.json()["skills"] == [{"name": "python", "source": "manual", "proficiency": None}]

    listed_skills = client.get(f"/api/profiles/{profile_id}/skills")
    assert listed_skills.status_code == 200
    assert listed_skills.json() == added_skills.json()

    first_search = client.post("/api/jobs/search", json={"role": "Python Developer", "num_results": 1})
    assert first_search.status_code == 201
    first_data = first_search.json()
    first_run_id = first_data["search_run_id"]
    assert first_data["jobs_saved"] == 1
    assert first_data["duplicates_skipped"] == 0
    assert first_data["jobs"][0]["company"] == "Example Labs"
    assert set(first_data["jobs"][0]["skills"]) == {"FastAPI", "Python"}

    overview = client.get(f"/api/analysis/overview?search_run_id={first_run_id}")
    assert overview.status_code == 200
    assert overview.json()["total_jobs"] == 1
    assert overview.json()["unique_companies"] == 1

    skill_demand = client.get(f"/api/analysis/skills?search_run_id={first_run_id}")
    assert skill_demand.status_code == 200
    assert {item["canonical_name"] for item in skill_demand.json()["skills"]} == {"python", "fastapi"}

    skill_gap = client.post("/api/analysis/skill-gap", json={"profile_id": profile_id, "search_run_id": first_run_id})
    assert skill_gap.status_code == 200
    assert skill_gap.json()["match_percentage"] == 50.0
    assert [item["canonical_name"] for item in skill_gap.json()["matched_skills"]] == ["python"]
    assert [item["canonical_name"] for item in skill_gap.json()["missing_skills"]] == ["fastapi"]
    assert skill_gap.json()["recommendation_mode"] == "deterministic"

    second_search = client.post("/api/jobs/search", json={"role": "Python Developer", "num_results": 1})
    assert second_search.status_code == 201
    second_data = second_search.json()
    assert second_data["jobs_saved"] == 0
    assert second_data["duplicates_skipped"] == 1

    second_overview = client.get(f"/api/analysis/overview?search_run_id={second_data['search_run_id']}")
    assert second_overview.status_code == 200
    assert second_overview.json()["total_jobs"] == 1

    with Session(session_factory.kw["bind"]) as session:
        assert session.scalar(select(func.count()).select_from(Job)) == 1
        assert session.scalar(select(func.count()).select_from(SearchRunJob)) == 2


def test_api_errors_are_safe_and_use_expected_statuses(api_client, monkeypatch: pytest.MonkeyPatch) -> None:
    client, _ = api_client

    missing_profile = client.get("/api/profiles/999/skills")
    assert missing_profile.status_code == 404
    assert missing_profile.json()["detail"] == "Profile not found."

    profile = client.post("/api/profiles", json={"target_role": "Python Developer"})
    assert profile.status_code == 201
    missing_run = client.post(
        "/api/analysis/skill-gap",
        json={"profile_id": profile.json()["id"], "search_run_id": 999},
    )
    assert missing_run.status_code == 404
    assert missing_run.json()["detail"] == "Search run not found."

    class FailingExaService:
        def search_jobs(self, role: str, num_results: int) -> list[dict[str, object]]:
            raise ExaSearchError("provider-secret-value")

    monkeypatch.setattr("app.services.job_service.ExaService", FailingExaService)
    provider_failure = client.post("/api/jobs/search", json={"role": "Python Developer", "num_results": 1})
    assert provider_failure.status_code == 502
    assert provider_failure.json()["detail"] == "Job search provider is unavailable. Please try again shortly."
    assert "provider-secret-value" not in provider_failure.text

    monkeypatch.setattr("app.services.job_service.ExaService", ExaService)
    monkeypatch.setattr(settings, "exa_api_key", None)
    configuration_failure = client.post("/api/jobs/search", json={"role": "Python Developer", "num_results": 1})
    assert configuration_failure.status_code == 503
    assert configuration_failure.json()["detail"] == "EXA_API_KEY is not configured. Add it to your .env file."

"""Deterministic tests for conservative job-page relevance filtering."""

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
import app.models
from app.services.job_quality import JobQualityService
from app.services.job_service import run_job_search


def test_high_quality_job_detail_page_scores_well() -> None:
    result = {
        "url": "https://careers.example.com/jobs/python-developer",
        "title": "Python Developer",
        "text": "Company: Example Labs\nLocation: Bengaluru\nFull-time\nRequirements: Python and FastAPI.",
    }

    quality = JobQualityService().assess(result)

    assert quality.score >= 7
    assert quality.is_obvious_noise is False


def test_obvious_search_navigation_noise_is_removed() -> None:
    noise = {
        "url": "https://example.com/jobs",
        "title": "Job Search Results",
        "text": "Filter jobs, view saved jobs, and update cookie preferences.",
    }

    assert JobQualityService().rank_and_filter([noise]) == []


def test_informational_article_is_removed_and_borderline_result_remains() -> None:
    article = {
        "url": "https://example.com/blog/python-career-advice",
        "title": "How to prepare for Python interviews",
        "text": "This article shares career advice for candidates.",
    }
    borderline = {
        "url": "https://example.com/listings/123",
        "title": "Python Developer",
        "text": "Work with Python on a small product team.",
    }

    ranked = JobQualityService().rank_and_filter([article, borderline])

    assert [item["title"] for item in ranked] == ["Python Developer"]
    assert all(item["_quality_score"] >= 0 for item in ranked)


def test_ranking_places_stronger_job_result_before_borderline_result() -> None:
    borderline = {
        "url": "https://example.com/listings/123",
        "title": "Python Developer",
        "text": "Work with Python.",
    }
    detailed = {
        "url": "https://example.com/jobs/python-developer",
        "title": "Python Developer",
        "text": "Company: Example Labs\nRequirements: Python and FastAPI\nApply now.",
    }

    ranked = JobQualityService().rank_and_filter([borderline, detailed])

    assert [item["url"] for item in ranked] == [detailed["url"], borderline["url"]]


def test_job_search_applies_quality_filtering_once(monkeypatch) -> None:
    class FakeExaService:
        def search_jobs(self, role: str, num_results: int) -> list[dict[str, object]]:
            return [
                {
                    "url": "https://example.com/jobs/python-developer",
                    "title": "Python Developer",
                    "text": "Requirements: Python and FastAPI.",
                }
            ]

    calls = 0
    original = JobQualityService.rank_and_filter

    def tracked_rank_and_filter(self, results: list[dict[str, object]]) -> list[dict[str, object]]:
        nonlocal calls
        calls += 1
        return original(self, results)

    monkeypatch.setattr("app.services.job_service.ExaService", FakeExaService)
    monkeypatch.setattr(JobQualityService, "rank_and_filter", tracked_rank_and_filter)
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        run_job_search(session, "Python Developer", 1)

    assert calls == 1

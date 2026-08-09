"""Mocked tests for the Exa integration wrapper."""

from types import SimpleNamespace

import pytest

from app.services.exa_service import ExaSearchError, ExaService


def test_search_jobs_requests_text_and_returns_results(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: dict[str, object] = {}

    class FakeExa:
        def __init__(self, api_key: str) -> None:
            calls["api_key"] = api_key

        def search(self, query: str, **kwargs: object) -> SimpleNamespace:
            calls["query"] = query
            calls["options"] = kwargs
            return SimpleNamespace(results=[{"title": "Junior Python Developer", "url": "https://jobs.example.com/1", "text": "Python and FastAPI"}])

    monkeypatch.setattr("app.services.exa_service.Exa", FakeExa)
    service = ExaService(api_key="test-key")

    results = service.search_jobs("Python Developer Fresher", 5)

    assert results[0]["title"] == "Junior Python Developer"
    assert "Python Developer Fresher job opening" in calls["query"]
    assert calls["options"] == {"type": "auto", "num_results": 5, "contents": {"text": {"max_characters": 6000}, "highlights": True}}


def test_search_jobs_fetches_missing_text(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeExa:
        def __init__(self, api_key: str) -> None:
            pass

        def search(self, query: str, **kwargs: object) -> SimpleNamespace:
            return SimpleNamespace(results=[{"title": "Job", "url": "https://jobs.example.com/2"}])

        def get_contents(self, urls: list[str], text: bool) -> SimpleNamespace:
            assert urls == ["https://jobs.example.com/2"]
            assert text is True
            return SimpleNamespace(results=[{"url": urls[0], "text": "Retrieved job description"}])

    monkeypatch.setattr("app.services.exa_service.Exa", FakeExa)
    results = ExaService(api_key="test-key").search_jobs("Python Developer", 1)

    assert results[0]["text"] == "Retrieved job description"


def test_search_jobs_hides_provider_exception(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeExa:
        def __init__(self, api_key: str) -> None:
            pass

        def search(self, query: str, **kwargs: object) -> None:
            raise RuntimeError("Do not reveal provider details")

    monkeypatch.setattr("app.services.exa_service.Exa", FakeExa)

    with pytest.raises(ExaSearchError, match="Exa could not complete"):
        ExaService(api_key="test-key").search_jobs("Python Developer", 1)

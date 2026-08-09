"""Small, testable wrapper around the official Exa Python SDK."""

from typing import Any

from exa_py import Exa

from app.config import settings


class ExaConfigurationError(Exception):
    """Raised when the Exa client cannot be configured safely."""


class ExaSearchError(Exception):
    """Raised when Exa cannot complete a search request."""


class ExaService:
    """Search job-related pages and obtain their available page content."""

    def __init__(self, api_key: str | None = None) -> None:
        configured_key = api_key or settings.exa_api_key
        if not configured_key:
            raise ExaConfigurationError("EXA_API_KEY is not configured. Add it to your .env file.")
        self.client = Exa(api_key=configured_key)

    def search_jobs(self, role: str, num_results: int) -> list[dict[str, Any]]:
        """Find relevant job pages, requesting text and highlights with each result."""

        query = f"{role} job opening requirements qualifications technical skills"
        try:
            response = self.client.search(
                query,
                type="auto",
                num_results=num_results,
                contents={
                    "text": {"max_characters": 6_000},
                    "highlights": True,
                },
            )
        except Exception as error:
            raise ExaSearchError("Exa could not complete the job search.") from error

        raw_results = self._get_value(response, "results", []) or []
        results = [self._to_dictionary(result) for result in raw_results]
        return self._retrieve_missing_text(results)

    def _retrieve_missing_text(self, results: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Fetch content separately only when a search result contains no text."""

        missing_urls = [item["url"] for item in results if item.get("url") and not item.get("text")]
        if not missing_urls:
            return results

        try:
            contents_response = self.client.get_contents(missing_urls, text=True)
        except Exception:
            # The original search results remain useful even if an individual crawl fails.
            return results

        content_by_url = {
            item.get("url"): self._to_dictionary(item)
            for item in self._get_value(contents_response, "results", []) or []
        }
        for result in results:
            content = content_by_url.get(result.get("url"))
            if content and content.get("text"):
                result["text"] = content["text"]
        return results

    @staticmethod
    def _get_value(value: Any, name: str, default: Any = None) -> Any:
        if isinstance(value, dict):
            return value.get(name, default)
        return getattr(value, name, default)

    @classmethod
    def _to_dictionary(cls, value: Any) -> dict[str, Any]:
        if isinstance(value, dict):
            return value
        if hasattr(value, "model_dump"):
            return value.model_dump()
        if hasattr(value, "dict"):
            return value.dict()
        return {
            key: cls._get_value(value, key)
            for key in ("id", "title", "url", "text", "highlights", "published_date")
            if cls._get_value(value, key) is not None
        }

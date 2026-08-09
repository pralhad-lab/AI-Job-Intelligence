"""Transparent, deterministic relevance scoring for Exa job-page results."""

from dataclasses import dataclass
from urllib.parse import urlsplit

from app.services.extraction_service import ExtractionService


@dataclass
class JobQuality:
    score: int
    is_obvious_noise: bool


class JobQualityService:
    """Rank likely job-detail pages while retaining borderline results for review."""

    JOB_TERMS = ("responsibilities", "requirements", "qualifications", "experience", "apply", "job description")
    NOISE_TERMS = ("saved jobs", "search results", "filter jobs", "sign in to save", "cookie preferences")
    INFO_PAGE_TERMS = (
        "career guide",
        "career advice",
        "occupational outlook",
        "how to become",
        "what does a ",
        "job description template",)

    INFO_URL_TERMS = (
        "/career-advice/",
        "/career-guide/",
        "/job-description-template/",)

    def assess(self, result: dict[str, object]) -> JobQuality:
        title = str(result.get("title") or "")
        text = str(result.get("text") or result.get("highlights") or "")
        combined = f"{title}\n{text}".lower()
        url_path = urlsplit(str(result.get("url") or "")).path.lower()
        extracted = ExtractionService().extract(text, existing_title=title)
        score = 0
        if title and ExtractionService()._has_role_word(title):
            score += 2
        if any(token in url_path for token in ("job", "career", "position", "opening")):
            score += 2
        if any(term in combined for term in self.JOB_TERMS):
            score += 2
        if extracted.company:
            score += 1
        if extracted.location:
            score += 1
        if extracted.employment_type or extracted.experience_min_years is not None:
            score += 1
        if extracted.skills:
            score += 1
        is_info_page = any(term in combined for term in self.INFO_PAGE_TERMS) or any(
            term in url_path for term in self.INFO_URL_TERMS
        )
        is_noise = (
            any(term in combined for term in self.NOISE_TERMS) and score < 3
        ) or is_info_page
        return JobQuality(score=score, is_obvious_noise=is_noise)

    def rank_and_filter(self, results: list[dict[str, object]]) -> list[dict[str, object]]:
        """Drop only obvious navigation/search noise and rank retained source results."""

        scored = []
        for result in results:
            quality = self.assess(result)
            if quality.is_obvious_noise:
                continue
            enriched = dict(result)
            enriched["_quality_score"] = quality.score
            scored.append(enriched)
        return sorted(scored, key=lambda item: int(item.get("_quality_score", 0)), reverse=True)

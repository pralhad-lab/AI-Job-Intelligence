"""Deterministic extraction of job fields and technical skills."""

import re
from dataclasses import dataclass

from app.utils.normalization import load_skill_taxonomy, normalize_text


@dataclass
class DetectedSkill:
    canonical: str
    confidence: float
    is_required: bool | None


@dataclass
class ExtractedJobData:
    title: str | None = None
    company: str | None = None
    location: str | None = None
    employment_type: str | None = None
    experience_min_years: int | None = None
    experience_max_years: int | None = None
    qualifications: str | None = None
    skills: list[DetectedSkill] | None = None


class ExtractionService:
    """Rule-based extractor designed to be transparent and easy to improve."""

    REQUIRED_MARKERS = ("required", "require", "requires", "must have", "mandatory", "essential", "you must")
    PREFERRED_MARKERS = ("preferred", "nice to have", "good to have", "bonus", "plus")
    ROLE_WORDS = ("developer", "engineer", "analyst", "designer", "manager", "intern", "consultant", "architect")
    KNOWN_CITIES = ("bengaluru", "bangalore", "chennai", "hyderabad", "pune", "mumbai", "delhi", "gurugram", "noida", "kolkata")

    def extract(self, description: str | None, existing_title: str | None = None) -> ExtractedJobData:
        """Extract only fields supported by explicit labels or conservative patterns."""

        content = description or ""
        return ExtractedJobData(
            title=self._label_value(content, ("job title", "position", "role")) or existing_title,
            company=self._company_value(content, existing_title),
            location=self._location_value(content),
            employment_type=self._employment_type(content),
            experience_min_years=self._experience_range(content)[0],
            experience_max_years=self._experience_range(content)[1],
            qualifications=self._qualification_value(content),
            skills=self.detect_skills(content),
        )

    def detect_skills(self, description: str | None) -> list[DetectedSkill]:
        """Find taxonomy skills and cautiously classify nearby requirement language."""

        text = normalize_text(description or "")
        detections: dict[str, DetectedSkill] = {}
        for canonical, skill in load_skill_taxonomy().items():
            aliases = sorted(skill["aliases"], key=len, reverse=True)
            for alias in aliases:
                match = re.search(self._alias_pattern(normalize_text(alias)), text)
                if not match:
                    continue
                requirement = self._requirement_status(text, match.start(), match.end())
                confidence = 0.95 if requirement is not None else 0.8
                candidate = DetectedSkill(canonical=canonical, confidence=confidence, is_required=requirement)
                detections[canonical] = self._prefer_detection(detections.get(canonical), candidate)
                break
        return list(detections.values())

    @staticmethod
    def _alias_pattern(alias: str) -> str:
        """Match an alias without allowing it inside a longer alphanumeric word."""

        return rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])"

    def _requirement_status(self, text: str, start: int, end: int) -> bool | None:
        context = text[max(0, start - 100) : min(len(text), end + 100)]
        candidate_offset = start - max(0, start - 100)
        nearby_markers: list[tuple[int, bool]] = []
        for marker in self.REQUIRED_MARKERS:
            nearby_markers.extend((abs(match.start() - candidate_offset), True) for match in re.finditer(re.escape(marker), context))
        for marker in self.PREFERRED_MARKERS:
            nearby_markers.extend((abs(match.start() - candidate_offset), False) for match in re.finditer(re.escape(marker), context))
        return min(nearby_markers, default=(0, None), key=lambda item: item[0])[1]

    @staticmethod
    def _prefer_detection(current: DetectedSkill | None, new: DetectedSkill) -> DetectedSkill:
        if current is None or new.confidence > current.confidence:
            return new
        if current.is_required is not True and new.is_required is True:
            return new
        return current

    @staticmethod
    def _label_value(content: str, labels: tuple[str, ...]) -> str | None:
        for label in labels:
            match = re.search(rf"(?im)^\s*{re.escape(label)}\s*[:\-]\s*([^\n|]+)", content)
            if match:
                value = match.group(1).strip(" -:|")
                if value and len(value) <= 180:
                    return value
        return None

    def _company_value(self, content: str, existing_title: str | None) -> str | None:
        """Extract a company only from recognizable job-page metadata or hiring patterns."""

        labelled = self._label_value(content, ("company name", "company", "organisation", "organization", "employer"))
        if labelled and self._is_company_candidate(labelled):
            return labelled

        content_at_match = re.search(
            r"\bat\s+([A-Z][A-Za-z0-9&.,'() -]{1,80}?)(?=\s+\bin\b|\s*$)",
            content,
        )
        if content_at_match and self._is_company_candidate(content_at_match.group(1)):
            return content_at_match.group(1).strip()

        title = existing_title or ""
        title_metadata = re.match(r"^\s*([^|·]{2,90})\s*[|·]\s*([^|·]{2,120})\s*$", title)
        if title_metadata:
            left, right = (part.strip() for part in title_metadata.groups())
            if self._has_role_word(right) and self._is_company_candidate(left):
                return left
        separator_match = re.match(
            r"^\s*(.+?)\s+[—–-]\s+([A-Z][A-Za-z0-9&.,'() ]{1,80}?)(?:\s+\|\s+.*)?\s*$",
            title,
        )
        if separator_match and self._has_role_word(separator_match.group(1)):
            company = separator_match.group(2).strip()
            if self._is_company_candidate(company):
                return company

        at_match = re.match(r"^\s*.+?\s+at\s+([A-Z][A-Za-z0-9&.,' -]{1,80})\s*$", title)
        if at_match and self._has_role_word(title) and self._is_company_candidate(at_match.group(1)):
            return at_match.group(1).strip()

        hiring_match = re.search(r"(?im)^\s*([A-Z][A-Za-z0-9&.,' -]{1,80}?)\s+is hiring\b", content)
        if hiring_match and self._is_company_candidate(hiring_match.group(1)):
            return hiring_match.group(1).strip()
        return None

    def _location_value(self, content: str) -> str | None:
        """Extract only explicit remote/hybrid or known-location patterns to avoid false positives."""

        labelled = self._label_value(content, ("job location", "work location", "location", "location type"))
        if labelled:
            cleaned = self._clean_location(labelled)
            if cleaned:
                return cleaned

        remote_match = re.search(r"(?im)^\s*((?:remote|hybrid)(?:\s*[-,]\s*[A-Za-z ]{2,60})?)\s*$", content)
        if remote_match:
            return self._clean_location(remote_match.group(1))
        based_match = re.search(r"(?i)\bbased\s+in\s+([A-Za-z ]{2,60})(?:[.\n,]|$)", content)
        if based_match:
            cleaned = self._clean_location(based_match.group(1))
            if cleaned:
                return cleaned

        city_pattern = "|".join(re.escape(city) for city in self.KNOWN_CITIES)
        city_match = re.search(
            rf"(?i)\b({city_pattern})(?:\s*,\s*(?:karnataka|tamil nadu|telangana|maharashtra|delhi|india))?\b",
            content,
        )
        return self._clean_location(city_match.group(0)) if city_match else None

    def _clean_location(self, value: str) -> str | None:
        candidate = re.sub(r"\s+", " ", value).strip(" -|,.")
        lowered = candidate.lower()
        if not candidate or len(candidate) > 80 or any(word in lowered for word in self.ROLE_WORDS):
            return None
        if lowered.startswith("remote") or lowered.startswith("hybrid"):
            return candidate.title() if "-" in candidate or "," in candidate else candidate.capitalize()
        if any(city in lowered for city in self.KNOWN_CITIES):
            return candidate
        return None

    def _is_company_candidate(self, value: str) -> bool:
        candidate = re.sub(r"\s+", " ", value).strip(" -:|")
        lowered = candidate.lower()
        disallowed = ("job", "career", "search", "requirement", "responsibil", "location", "skill", "apply")
        return bool(
            2 <= len(candidate) <= 90
            and not any(word in lowered for word in disallowed)
            and not self._has_role_word(candidate)
            and re.fullmatch(r"[A-Za-z0-9&.,'() -]+", candidate)
        )

    def _has_role_word(self, value: str) -> bool:
        lowered = value.lower()
        return any(re.search(rf"\b{word}\b", lowered) for word in self.ROLE_WORDS)

    def _employment_type(self, content: str) -> str | None:
        labelled = self._label_value(content, ("employment type", "job type"))
        if labelled:
            return labelled.lower().replace(" ", "-")
        match = re.search(r"(?i)\b(full[ -]?time|part[ -]?time|contract|internship|temporary)\b", content)
        return match.group(1).lower().replace(" ", "-") if match else None

    @staticmethod
    def _experience_range(content: str) -> tuple[int | None, int | None]:
        range_match = re.search(r"(?i)\b(\d{1,2})\s*(?:-|to)\s*(\d{1,2})\+?\s*years?\s+(?:of\s+)?experience", content)
        if range_match:
            return int(range_match.group(1)), int(range_match.group(2))
        minimum_match = re.search(r"(?i)\b(?:minimum of |at least )(\d{1,2})\+?\s*years?\s+(?:of\s+)?experience", content)
        if minimum_match:
            return int(minimum_match.group(1)), None
        exact_match = re.search(r"(?i)\b(\d{1,2})\+?\s*years?\s+(?:of\s+)?experience", content)
        return (int(exact_match.group(1)), None) if exact_match else (None, None)

    @staticmethod
    def _qualification_value(content: str) -> str | None:
        match = re.search(
            r"(?ims)^\s*(?:qualifications?|education)\s*[:\-]?\s*(.+?)(?=^\s*(?:responsibilities|requirements|skills|benefits)\s*[:\-]?|\Z)",
            content,
        )
        if not match:
            return None
        value = re.sub(r"\s+", " ", match.group(1)).strip(" -:|")
        return value[:500] if value else None

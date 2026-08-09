"""Rule-based extraction tests with local sample job content."""

import pytest

from app.services.extraction_service import ExtractionService

DESCRIPTION = """Job Title: Junior Python Developer
Company: Example Labs
Location: Bengaluru, India
Employment Type: Full-time
We require Python, FastAPI, PostgreSQL, and Docker. React is preferred.
Candidates need 1-3 years of experience.
Qualifications:
Bachelor's degree in Computer Science or related field.
Responsibilities:
Build reliable REST APIs.
"""


def test_extracts_labeled_job_fields() -> None:
    result = ExtractionService().extract(DESCRIPTION)

    assert result.title == "Junior Python Developer"
    assert result.company == "Example Labs"
    assert result.location == "Bengaluru, India"
    assert result.employment_type == "full-time"
    assert (result.experience_min_years, result.experience_max_years) == (1, 3)
    assert result.qualifications == "Bachelor's degree in Computer Science or related field."


def test_detects_normalized_skills_and_requirement_status() -> None:
    skills = {item.canonical: item for item in ExtractionService().detect_skills(DESCRIPTION)}

    assert set(skills) >= {"python", "fastapi", "postgresql", "docker", "react", "rest_api"}
    assert skills["python"].is_required is True
    assert skills["react"].is_required is False
    assert skills["rest_api"].is_required is None


def test_missing_fields_are_none_and_skill_duplicates_are_avoided() -> None:
    result = ExtractionService().extract("We use Python, python3, and PostgreSQL.")

    assert result.company is None
    assert result.location is None
    assert result.experience_min_years is None
    assert [item.canonical for item in result.skills].count("python") == 1


@pytest.mark.parametrize(
    ("content", "title", "expected_company"),
    [
        ("Company: Example Labs\nRequirements: Python", None, "Example Labs"),
        ("Requirements: Python", "Example Labs | Python Developer", "Example Labs"),
        ("Example Labs is hiring Python Developers\nRequirements: Python", None, "Example Labs"),
        ("Requirements: Python\nLocation: Bengaluru", "Python Developer", None),
    ],
)
def test_company_extraction_regression_patterns(content: str, title: str | None, expected_company: str | None) -> None:
    assert ExtractionService().extract(content, existing_title=title).company == expected_company

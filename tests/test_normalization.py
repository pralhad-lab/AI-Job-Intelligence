"""Tests for canonical skill normalization."""

from app.utils.normalization import normalize_skill, unique_normalized_skills


def test_aliases_normalize_to_canonical_skills() -> None:
    assert normalize_skill(" Postgres ") == "postgresql"
    assert normalize_skill("JS") == "javascript"
    assert normalize_skill("React.js") == "react"
    assert normalize_skill("FAST API") == "fastapi"


def test_unique_normalized_skills_removes_alias_duplicates() -> None:
    assert unique_normalized_skills(["Python", "python3", "Postgres", "PostgreSQL", "Unknown"]) == ["python", "postgresql"]

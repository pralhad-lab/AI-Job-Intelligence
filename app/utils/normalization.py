"""Skill-taxonomy loading and normalization helpers."""

import json
import re
from functools import lru_cache

from app.config import PROJECT_ROOT

TAXONOMY_PATH = PROJECT_ROOT / "app" / "data" / "skill_taxonomy.json"


def normalize_text(value: str) -> str:
    """Return lowercase text with consecutive whitespace collapsed."""

    return re.sub(r"\s+", " ", value.strip().lower())


@lru_cache(maxsize=1)
def load_skill_taxonomy() -> dict[str, dict[str, object]]:
    """Load skills keyed by their canonical name from the JSON taxonomy."""

    with TAXONOMY_PATH.open(encoding="utf-8") as taxonomy_file:
        skills = json.load(taxonomy_file)["skills"]
    return {item["canonical"]: item for item in skills}


@lru_cache(maxsize=1)
def alias_to_canonical() -> dict[str, str]:
    """Build a normalized alias lookup including each canonical name."""

    aliases: dict[str, str] = {}
    for canonical, skill in load_skill_taxonomy().items():
        aliases[normalize_text(canonical)] = canonical
        for alias in skill["aliases"]:
            aliases[normalize_text(alias)] = canonical
    return aliases


def normalize_skill(value: str) -> str | None:
    """Map a skill name or alias to a known canonical skill, when available."""

    return alias_to_canonical().get(normalize_text(value))


def unique_normalized_skills(values: list[str]) -> list[str]:
    """Normalize known skills and preserve the first occurrence of each one."""

    unique: list[str] = []
    seen: set[str] = set()
    for value in values:
        canonical = normalize_skill(value)
        if canonical and canonical not in seen:
            seen.add(canonical)
            unique.append(canonical)
    return unique

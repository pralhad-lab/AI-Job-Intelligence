"""Optional OpenAI-powered narrative recommendations with safe validation."""

import json
from dataclasses import dataclass
from typing import Any

from openai import OpenAI
from pydantic import BaseModel, Field, ValidationError

from app.config import settings


class LLMRecommendationItem(BaseModel):
    """The narrow, non-authoritative portion the model is allowed to produce."""

    canonical_name: str = Field(min_length=1, max_length=120)
    explanation: str = Field(min_length=1, max_length=500)
    practice_direction: str = Field(min_length=1, max_length=300)


class LLMRecommendationPayload(BaseModel):
    recommendations: list[LLMRecommendationItem] = Field(max_length=30)


@dataclass
class RecommendationNarrative:
    explanation: str
    practice_direction: str


class RecommendationService:
    """Request structured, optional advice without giving the model raw resume text."""

    def generate(self, target_role: str, matched_skills: list[str], missing_skills: list[dict[str, Any]]) -> dict[str, RecommendationNarrative] | None:
        """Return validated narratives, or None so callers can use deterministic advice."""

        if not settings.llm_api_key or not settings.llm_model or not missing_skills:
            return None
        try:
            client = OpenAI(api_key=settings.llm_api_key, timeout=settings.llm_timeout_seconds)
            response = client.responses.create(
                model=settings.llm_model,
                store=False,
                instructions=(
                    "You are a concise career-learning coach. Return JSON only. Use only the supplied canonical skill names. "
                    "Do not invent skills, demand percentages, job counts, or scores. Explain why each missing skill matters "
                    "and suggest one practical exercise."
                ),
                input=json.dumps({"target_role": target_role, "matched_skills": matched_skills, "missing_skills": missing_skills}),
                text={"format": self._response_format()},
            )
            return self._validate_response(response.output_text, {item["canonical_name"] for item in missing_skills})
        except Exception:
            # Availability of an external model must never prevent gap analysis.
            return None

    @staticmethod
    def _response_format() -> dict[str, Any]:
        return {
            "type": "json_schema",
            "name": "skill_gap_recommendations",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {
                    "recommendations": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "canonical_name": {"type": "string"},
                                "explanation": {"type": "string"},
                                "practice_direction": {"type": "string"},
                            },
                            "required": ["canonical_name", "explanation", "practice_direction"],
                            "additionalProperties": False,
                        },
                    }
                },
                "required": ["recommendations"],
                "additionalProperties": False,
            },
        }

    @staticmethod
    def _validate_response(raw_json: str, permitted_skills: set[str]) -> dict[str, RecommendationNarrative] | None:
        """Reject malformed, duplicate, or non-market skills returned by the model."""

        try:
            payload = LLMRecommendationPayload.model_validate(json.loads(raw_json))
        except (json.JSONDecodeError, ValidationError):
            return None
        names = [item.canonical_name for item in payload.recommendations]
        if len(names) != len(set(names)) or set(names) != permitted_skills:
            return None
        return {item.canonical_name: RecommendationNarrative(item.explanation, item.practice_direction) for item in payload.recommendations}

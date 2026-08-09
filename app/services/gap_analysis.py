"""Deterministic comparison between a profile and one job-market search run."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.profile import UserProfile
from app.models.search import SearchRun
from app.models.skill import Skill, UserSkill
from app.services.recommendation_service import RecommendationNarrative, RecommendationService
from app.services.skill_analysis import SkillAnalysisService, SkillDemand


class GapAnalysisValidationError(Exception):
    """Returned when a profile or search run cannot support meaningful analysis."""


@dataclass
class GapSkill:
    name: str
    canonical_name: str
    category: str | None
    demand_percentage: float
    jobs_count: int
    priority: str


@dataclass
class SkillGapAnalysis:
    profile_id: int
    search_run_id: int
    target_role: str
    market_skill_count: int
    user_skill_count: int
    match_percentage: float
    matched_skills: list[GapSkill]
    missing_skills: list[GapSkill]
    recommendations: list[tuple[GapSkill, int, RecommendationNarrative]]
    recommendation_mode: str


class GapAnalysisService:
    """Use canonical skills and database demand figures to build a transparent gap report."""

    def __init__(self, recommendation_service: RecommendationService | None = None) -> None:
        self.recommendation_service = recommendation_service or RecommendationService()

    def analyze(self, database_session: Session, profile_id: int, search_run_id: int) -> SkillGapAnalysis:
        profile = database_session.get(UserProfile, profile_id)
        if not profile:
            raise GapAnalysisValidationError("Profile not found.")
        search_run = database_session.get(SearchRun, search_run_id)
        if not search_run:
            raise GapAnalysisValidationError("Search run not found.")
        user_skills = self._profile_skills(database_session, profile_id)
        if not user_skills:
            raise GapAnalysisValidationError("Add at least one profile skill before running skill-gap analysis.")

        total_jobs, market_demand = SkillAnalysisService().get_skill_demand(database_session, search_run_id)
        if total_jobs == 0:
            raise GapAnalysisValidationError("This search run has no stored jobs to analyze.")

        market_skills = [self._gap_skill(item) for item in market_demand]
        matched = [skill for skill in market_skills if skill.canonical_name in user_skills]
        missing = [skill for skill in market_skills if skill.canonical_name not in user_skills]
        match_percentage = round(len(matched) / len(market_skills) * 100, 1) if market_skills else 0.0
        narratives = self.recommendation_service.generate(
            target_role=profile.target_role or search_run.query,
            matched_skills=[skill.canonical_name for skill in matched],
            missing_skills=[self._recommendation_context(skill) for skill in missing],
        )
        recommendation_mode = "llm" if narratives is not None else "deterministic"
        recommendations = [
            (skill, index, narratives.get(skill.canonical_name) if narratives else self._fallback_narrative(skill, profile.target_role or search_run.query))
            for index, skill in enumerate(missing, start=1)
        ]
        return SkillGapAnalysis(
            profile_id=profile_id, search_run_id=search_run_id, target_role=profile.target_role or search_run.query,
            market_skill_count=len(market_skills), user_skill_count=len(user_skills), match_percentage=match_percentage,
            matched_skills=matched, missing_skills=missing, recommendations=recommendations, recommendation_mode=recommendation_mode,
        )

    @staticmethod
    def priority_for_demand(demand_percentage: float) -> str:
        """High is >=50%, Medium is >=25%, and Low is below 25% demand."""

        if demand_percentage >= 50:
            return "High"
        if demand_percentage >= 25:
            return "Medium"
        return "Low"

    @staticmethod
    def _profile_skills(database_session: Session, profile_id: int) -> set[str]:
        statement = select(Skill.normalized_name).join(UserSkill, UserSkill.skill_id == Skill.id).where(UserSkill.profile_id == profile_id)
        return set(database_session.scalars(statement))

    def _gap_skill(self, demand: SkillDemand) -> GapSkill:
        return GapSkill(demand.name, demand.canonical_name, demand.category, demand.demand_percentage, demand.jobs_count, self.priority_for_demand(demand.demand_percentage))

    @staticmethod
    def _recommendation_context(skill: GapSkill) -> dict[str, object]:
        return {"canonical_name": skill.canonical_name, "name": skill.name, "category": skill.category, "demand_percentage": skill.demand_percentage, "jobs_count": skill.jobs_count}

    @staticmethod
    def _fallback_narrative(skill: GapSkill, target_role: str) -> RecommendationNarrative:
        return RecommendationNarrative(
            explanation=f"{skill.name} appears in {skill.demand_percentage}% of analyzed {target_role} job pages, so it is a {skill.priority.lower()}-priority gap.",
            practice_direction=f"Build a small {target_role} project feature that uses {skill.name}.",
        )

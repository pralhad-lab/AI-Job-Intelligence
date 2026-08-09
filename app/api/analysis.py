"""Routes for search-run-scoped job-market intelligence."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.analysis import (
    MarketOverviewResponse,
    NameCountResponse,
    SkillDemandResponse,
    SkillsAnalysisResponse,
)
from app.schemas.gap_analysis import GapSkillResponse, RecommendationResponse, SkillGapRequest, SkillGapResponse
from app.services.gap_analysis import GapAnalysisService, GapAnalysisValidationError
from app.services.skill_analysis import SkillAnalysisService

router = APIRouter(prefix="/api/analysis", tags=["Analysis"])


def _skill_response(item: object) -> SkillDemandResponse:
    return SkillDemandResponse(
        name=item.name,
        canonical_name=item.canonical_name,
        category=item.category,
        jobs_count=item.jobs_count,
        demand_percentage=item.demand_percentage,
        required_count=item.required_count,
        preferred_count=item.preferred_count,
    )


@router.get("/skills", response_model=SkillsAnalysisResponse)
def get_skill_analysis(search_run_id: int | None = None, database_session: Session = Depends(get_db)) -> SkillsAnalysisResponse:
    """Rank skills for one search run, or all stored jobs when no ID is supplied."""

    total_jobs, skills = SkillAnalysisService().get_skill_demand(database_session, search_run_id)
    return SkillsAnalysisResponse(
        search_run_id=search_run_id,
        total_jobs_analyzed=total_jobs,
        total_unique_skills=len(skills),
        skills=[_skill_response(item) for item in skills],
    )


@router.get("/overview", response_model=MarketOverviewResponse)
def get_market_overview(search_run_id: int | None = None, database_session: Session = Depends(get_db)) -> MarketOverviewResponse:
    """Return headline metrics, leading skills, companies, and locations."""

    overview = SkillAnalysisService().get_market_overview(database_session, search_run_id)
    return MarketOverviewResponse(
        search_run_id=overview.search_run_id,
        total_jobs=overview.total_jobs,
        unique_companies=overview.unique_companies,
        unique_locations=overview.unique_locations,
        unique_skills=overview.unique_skills,
        most_demanded_skills=[_skill_response(item) for item in overview.most_demanded_skills],
        top_companies=[NameCountResponse(name=name, jobs_count=count) for name, count in overview.top_companies],
        top_locations=[NameCountResponse(name=name, jobs_count=count) for name, count in overview.top_locations],
    )


@router.post("/skill-gap", response_model=SkillGapResponse)
def get_skill_gap(payload: SkillGapRequest, database_session: Session = Depends(get_db)) -> SkillGapResponse:
    """Compare a profile's canonical skills with one role-specific search run."""

    try:
        analysis = GapAnalysisService().analyze(database_session, payload.profile_id, payload.search_run_id)
    except GapAnalysisValidationError as error:
        error_message = str(error)
        status_code = 404 if error_message in {"Profile not found.", "Search run not found."} else 400
        raise HTTPException(status_code=status_code, detail=error_message) from error

    def skill_response(skill: object) -> GapSkillResponse:
        return GapSkillResponse(
            name=skill.name,
            canonical_name=skill.canonical_name,
            category=skill.category,
            demand_percentage=skill.demand_percentage,
            jobs_count=skill.jobs_count,
            priority=skill.priority,
        )

    return SkillGapResponse(
        profile_id=analysis.profile_id,
        search_run_id=analysis.search_run_id,
        target_role=analysis.target_role,
        market_skill_count=analysis.market_skill_count,
        user_skill_count=analysis.user_skill_count,
        match_percentage=analysis.match_percentage,
        matched_skills=[skill_response(skill) for skill in analysis.matched_skills],
        missing_skills=[skill_response(skill) for skill in analysis.missing_skills],
        recommendations=[
            RecommendationResponse(
                **skill_response(skill).model_dump(),
                learning_order=order,
                explanation=narrative.explanation,
                practice_direction=narrative.practice_direction,
            )
            for skill, order, narrative in analysis.recommendations
        ],
        recommendation_mode=analysis.recommendation_mode,
    )

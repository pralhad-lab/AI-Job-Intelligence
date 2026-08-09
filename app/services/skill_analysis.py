"""Search-run-scoped market-demand calculations for extracted job data."""

from collections import Counter
from dataclasses import dataclass
import re

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.job import Job
from app.models.skill import JobSkill, Skill


@dataclass
class SkillDemand:
    name: str
    canonical_name: str
    category: str | None
    jobs_count: int
    demand_percentage: float
    required_count: int
    preferred_count: int


@dataclass
class MarketOverview:
    search_run_id: int | None
    total_jobs: int
    unique_companies: int
    unique_locations: int
    unique_skills: int
    most_demanded_skills: list[SkillDemand]
    top_companies: list[tuple[str, int]]
    top_locations: list[tuple[str, int]]


class SkillAnalysisService:
    """Calculate demand with distinct jobs as the denominator."""

    def get_skill_demand(self, database_session: Session, search_run_id: int | None = None) -> tuple[int, list[SkillDemand]]:
        """Return job total and descending skill rankings for an optional search run."""

        jobs = self._get_jobs(database_session, search_run_id)
        total_jobs = len(jobs)
        if total_jobs == 0:
            return 0, []

        job_ids = [job.id for job in jobs]
        statement = (
            select(JobSkill.job_id, JobSkill.is_required, Skill.name, Skill.normalized_name, Skill.category)
            .join(Skill, JobSkill.skill_id == Skill.id)
            .where(JobSkill.job_id.in_(job_ids))
        )
        grouped: dict[str, dict[str, object]] = {}
        for job_id, is_required, name, canonical, category in database_session.execute(statement):
            item = grouped.setdefault(
                canonical,
                {"name": name, "category": category, "jobs": set(), "required": set(), "preferred": set()},
            )
            item["jobs"].add(job_id)
            if is_required is True:
                item["required"].add(job_id)
            elif is_required is False:
                item["preferred"].add(job_id)

        demand = [
            SkillDemand(
                name=str(item["name"]),
                canonical_name=canonical,
                category=item["category"],
                jobs_count=len(item["jobs"]),
                demand_percentage=round(len(item["jobs"]) / total_jobs * 100, 1),
                required_count=len(item["required"]),
                preferred_count=len(item["preferred"]),
            )
            for canonical, item in grouped.items()
        ]
        return total_jobs, sorted(demand, key=lambda item: (-item.demand_percentage, -item.jobs_count, item.name.lower()))

    def get_market_overview(self, database_session: Session, search_run_id: int | None = None) -> MarketOverview:
        """Return aggregate role-market metrics without mixing job skill occurrences."""

        jobs = self._get_jobs(database_session, search_run_id)
        total_jobs, skill_demand = self.get_skill_demand(database_session, search_run_id)
        companies = self._count_distinct_values([job.company for job in jobs])
        locations = self._count_distinct_values([job.location for job in jobs])
        return MarketOverview(
            search_run_id=search_run_id,
            total_jobs=total_jobs,
            unique_companies=len(companies),
            unique_locations=len(locations),
            unique_skills=len(skill_demand),
            most_demanded_skills=skill_demand[:5],
            top_companies=companies.most_common(5),
            top_locations=locations.most_common(5),
        )

    @staticmethod
    def _get_jobs(database_session: Session, search_run_id: int | None) -> list[Job]:
        statement = select(Job)
        if search_run_id is not None:
            statement = statement.where(
                or_(
                    Job.search_run_id == search_run_id,
                    Job.search_runs.any(id=search_run_id),
                )
            )
        return list(database_session.scalars(statement))

    @staticmethod
    def _count_distinct_values(values: list[str | None]) -> Counter[str]:
        """Count labels case-insensitively while retaining the first readable spelling."""

        counts: Counter[str] = Counter()
        display_names: dict[str, str] = {}
        for value in values:
            if not value or not value.strip():
                continue
            display = re.sub(r"\s+", " ", value.strip())
            key = display.casefold()
            display_names.setdefault(key, display)
            counts[key] += 1
        return Counter({display_names[key]: count for key, count in counts.items()})

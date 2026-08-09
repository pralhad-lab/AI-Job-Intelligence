"""Association between reusable jobs and the searches that returned them."""

from sqlalchemy import ForeignKey, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class SearchRunJob(Base):
    """Link one globally stored job to one search run."""

    __tablename__ = "search_run_jobs"
    __table_args__ = (UniqueConstraint("search_run_id", "job_id", name="uq_search_run_job"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    search_run_id: Mapped[int] = mapped_column(ForeignKey("search_runs.id"), index=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), index=True)

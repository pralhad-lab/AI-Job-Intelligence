"""Model for a future job-search run."""

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class SearchRun(Base):
    """Stores metadata for one role-based search."""

    __tablename__ = "search_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    query: Mapped[str] = mapped_column(String(255), index=True)
    result_count: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(30), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    # New searches use jobs; legacy_jobs supports records stored before the link table.
    jobs: Mapped[list["Job"]] = relationship(secondary="search_run_jobs", back_populates="search_runs")
    legacy_jobs: Mapped[list["Job"]] = relationship(back_populates="search_run")

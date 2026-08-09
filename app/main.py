"""FastAPI application entry point."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.analysis import router as analysis_router
from app.api.health import router as health_router
from app.api.jobs import router as jobs_router
from app.api.profiles import router as profiles_router
from app.config import FRONTEND_DIR, settings
from app.database import Base, engine
import app.models  # Ensures all models are registered before tables are created.


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Create local tables when the application starts."""

    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Foundation API for job-market skill intelligence.",
    lifespan=lifespan,
)

app.include_router(health_router)
app.include_router(jobs_router)
app.include_router(analysis_router)
app.include_router(profiles_router)
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


@app.get("/", include_in_schema=False)
def dashboard() -> FileResponse:
    """Serve the starter dashboard."""

    return FileResponse(FRONTEND_DIR / "index.html")

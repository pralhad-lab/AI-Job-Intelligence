"""Routes for local user profiles, skills, and document uploads."""

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.schemas.profile import (
    AddSkillsRequest,
    CreateProfileRequest,
    ProfileResponse,
    ResumeUploadResponse,
    UserSkillResponse,
    UserSkillsResponse,
)
from app.services.profile_service import (
    ProfileNotFoundError,
    UnsupportedUploadError,
    UploadTooLargeError,
    add_manual_skills,
    create_profile,
    get_profile_skills,
    save_and_process_resume,
)
from app.services.resume_service import ResumeExtractionError

router = APIRouter(prefix="/api/profiles", tags=["Profiles"])


def _profile_not_found(error: ProfileNotFoundError) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error))


def _skills_response(profile_id: int, user_skills: list[object]) -> UserSkillsResponse:
    return UserSkillsResponse(
        profile_id=profile_id,
        skills=[
            UserSkillResponse(name=item.skill.normalized_name, source=item.source, proficiency=item.proficiency)
            for item in user_skills
        ],
    )


@router.post("", response_model=ProfileResponse, status_code=status.HTTP_201_CREATED)
def create_user_profile(payload: CreateProfileRequest, database_session: Session = Depends(get_db)) -> ProfileResponse:
    profile = create_profile(database_session, payload.name, payload.target_role)
    return ProfileResponse(id=profile.id, name=profile.name, target_role=profile.target_role, created_at=profile.created_at)


@router.post("/{profile_id}/skills", response_model=UserSkillsResponse)
def add_profile_skills(profile_id: int, payload: AddSkillsRequest, database_session: Session = Depends(get_db)) -> UserSkillsResponse:
    try:
        skills = add_manual_skills(database_session, profile_id, payload.skills)
    except ProfileNotFoundError as error:
        raise _profile_not_found(error) from error
    return _skills_response(profile_id, skills)


@router.get("/{profile_id}/skills", response_model=UserSkillsResponse)
def list_profile_skills(profile_id: int, database_session: Session = Depends(get_db)) -> UserSkillsResponse:
    try:
        skills = get_profile_skills(database_session, profile_id)
    except ProfileNotFoundError as error:
        raise _profile_not_found(error) from error
    return _skills_response(profile_id, skills)


@router.post("/{profile_id}/resume", response_model=ResumeUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_resume(
    profile_id: int,
    file: UploadFile = File(...),
    database_session: Session = Depends(get_db),
) -> ResumeUploadResponse:
    """Store and process one local PDF or DOCX resume without external transfer."""

    try:
        # Read only the configured limit plus one byte, preventing oversized files from being retained.
        max_bytes = settings.max_upload_size_mb * 1024 * 1024 + 1
        file_bytes = await file.read(max_bytes)
        resume, detected_skills = save_and_process_resume(
            database_session, profile_id, file.filename, file.content_type, file_bytes
        )
    except ProfileNotFoundError as error:
        raise _profile_not_found(error) from error
    except UploadTooLargeError as error:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail=str(error)) from error
    except (UnsupportedUploadError, ResumeExtractionError) as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    finally:
        await file.close()
    return ResumeUploadResponse(
        profile_id=profile_id,
        resume_id=resume.id,
        detected_skills=detected_skills,
        skill_count=len(detected_skills),
    )

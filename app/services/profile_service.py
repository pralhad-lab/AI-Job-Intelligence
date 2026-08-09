"""Profile, user-skill, and local resume persistence helpers."""

from pathlib import Path
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import PROJECT_ROOT, settings
from app.models.profile import Resume, UserProfile
from app.models.skill import Skill, UserSkill
from app.services.resume_service import detect_resume_skills, extract_resume_text
from app.utils.normalization import load_skill_taxonomy, unique_normalized_skills

ALLOWED_EXTENSIONS = {".pdf", ".docx"}
ALLOWED_CONTENT_TYPES = {
    ".pdf": {"application/pdf", "application/x-pdf"},
    ".docx": {"application/vnd.openxmlformats-officedocument.wordprocessingml.document"},
}


class ProfileNotFoundError(Exception):
    """Raised when a profile ID does not exist."""


class UnsupportedUploadError(Exception):
    """Raised for an unsupported extension or content type."""


class UploadTooLargeError(Exception):
    """Raised when a file exceeds the configured local upload limit."""


def create_profile(database_session: Session, name: str | None, target_role: str) -> UserProfile:
    """Create a local profile for a target role."""

    profile = UserProfile(name=name.strip() if name and name.strip() else None, target_role=target_role.strip())
    database_session.add(profile)
    database_session.commit()
    database_session.refresh(profile)
    return profile


def get_profile(database_session: Session, profile_id: int) -> UserProfile:
    profile = database_session.get(UserProfile, profile_id)
    if not profile:
        raise ProfileNotFoundError("Profile not found.")
    return profile


def add_manual_skills(database_session: Session, profile_id: int, skills: list[str]) -> list[UserSkill]:
    """Normalize user-entered skills and save each canonical skill at most once."""

    get_profile(database_session, profile_id)
    for canonical in unique_normalized_skills(skills):
        _upsert_user_skill(database_session, profile_id, canonical, source="manual")
    database_session.commit()
    return get_profile_skills(database_session, profile_id)


def get_profile_skills(database_session: Session, profile_id: int) -> list[UserSkill]:
    """Return only the requested profile's skills, in a stable order."""

    get_profile(database_session, profile_id)
    statement = (
        select(UserSkill)
        .join(Skill, UserSkill.skill_id == Skill.id)
        .where(UserSkill.profile_id == profile_id)
        .order_by(Skill.name)
    )
    return list(database_session.scalars(statement))


def save_and_process_resume(
    database_session: Session,
    profile_id: int,
    original_filename: str | None,
    content_type: str | None,
    file_bytes: bytes,
) -> tuple[Resume, list[str]]:
    """Validate, safely store, parse, and record a resume plus its skills."""

    get_profile(database_session, profile_id)
    extension = _validate_upload(original_filename, content_type, file_bytes)
    upload_dir = PROJECT_ROOT / settings.upload_dir
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_filename = f"{uuid4().hex}{extension}"
    file_path = upload_dir / safe_filename

    try:
        file_path.write_bytes(file_bytes)
        extracted_text = extract_resume_text(file_path, extension)
        detected_skills = detect_resume_skills(extracted_text)
        resume = Resume(
            profile_id=profile_id,
            original_filename=Path(original_filename or "resume").name,
            file_path=str(Path(settings.upload_dir) / safe_filename),
            extracted_text=extracted_text,
        )
        database_session.add(resume)
        for canonical in detected_skills:
            _upsert_user_skill(database_session, profile_id, canonical, source="resume")
        database_session.commit()
        database_session.refresh(resume)
        return resume, detected_skills
    except Exception:
        database_session.rollback()
        if file_path.exists():
            file_path.unlink()
        raise


def _validate_upload(original_filename: str | None, content_type: str | None, file_bytes: bytes) -> str:
    extension = Path(original_filename or "").suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise UnsupportedUploadError("Only PDF and DOCX resumes are supported.")
    if content_type and content_type.lower() not in ALLOWED_CONTENT_TYPES[extension]:
        raise UnsupportedUploadError("The file content type does not match a supported resume format.")
    if len(file_bytes) > settings.max_upload_size_mb * 1024 * 1024:
        raise UploadTooLargeError(f"Resume uploads must be {settings.max_upload_size_mb} MB or smaller.")
    if not file_bytes:
        raise UnsupportedUploadError("The uploaded resume is empty.")
    return extension


def _upsert_user_skill(database_session: Session, profile_id: int, canonical: str, source: str) -> UserSkill:
    statement = select(UserSkill).join(Skill).where(UserSkill.profile_id == profile_id, Skill.normalized_name == canonical)
    existing = database_session.scalar(statement)
    if existing:
        # A manually confirmed skill is more useful than a detector-only source.
        if source == "manual" and existing.source != "manual":
            existing.source = "manual"
        return existing

    taxonomy_entry = load_skill_taxonomy()[canonical]
    skill = database_session.scalar(select(Skill).where(Skill.normalized_name == canonical))
    if not skill:
        skill = Skill(
            name=str(taxonomy_entry["name"]),
            normalized_name=canonical,
            category=str(taxonomy_entry["category"]),
            aliases=list(taxonomy_entry["aliases"]),
        )
        database_session.add(skill)
        database_session.flush()
    user_skill = UserSkill(profile_id=profile_id, skill_id=skill.id, source=source)
    database_session.add(user_skill)
    return user_skill

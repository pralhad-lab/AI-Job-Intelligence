"""Request and response schemas for local user profiles and resumes."""

from datetime import datetime

from pydantic import BaseModel, Field


class CreateProfileRequest(BaseModel):
    name: str | None = Field(default=None, max_length=255)
    target_role: str = Field(min_length=2, max_length=255)


class ProfileResponse(BaseModel):
    id: int
    name: str | None
    target_role: str | None
    created_at: datetime


class AddSkillsRequest(BaseModel):
    skills: list[str] = Field(min_length=1, max_length=100)


class UserSkillResponse(BaseModel):
    name: str
    source: str
    proficiency: str | None


class UserSkillsResponse(BaseModel):
    profile_id: int
    skills: list[UserSkillResponse]


class ResumeUploadResponse(BaseModel):
    profile_id: int
    resume_id: int
    detected_skills: list[str]
    skill_count: int

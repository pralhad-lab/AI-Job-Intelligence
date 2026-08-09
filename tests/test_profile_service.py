"""Tests for local profiles, resumes, and user-skill persistence."""

from types import SimpleNamespace

import pytest
from docx import Document
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.config import settings
from app.database import Base
import app.models
from app.services import profile_service
from app.services.profile_service import (
    UnsupportedUploadError,
    UploadTooLargeError,
    add_manual_skills,
    create_profile,
    get_profile_skills,
    save_and_process_resume,
)
from app.services.resume_service import detect_resume_skills, extract_resume_text


def _session() -> Session:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    return Session(engine)


def _docx_bytes(tmp_path) -> bytes:
    path = tmp_path / "source.docx"
    document = Document()
    document.add_paragraph("Python developer with SQL, Git, and FastAPI experience.")
    document.save(path)
    return path.read_bytes()


def test_profile_creation_manual_skills_normalization_and_isolation() -> None:
    with _session() as session:
        first = create_profile(session, "Asha", "Python Developer")
        second = create_profile(session, None, "Java Developer")
        skills = add_manual_skills(session, first.id, ["Python", "python3", "Postgres", "Unknown Tool"])

        assert first.name == "Asha"
        assert {item.skill.normalized_name for item in skills} == {"python", "postgresql"}
        assert all(item.source == "manual" for item in skills)
        assert get_profile_skills(session, second.id) == []


def test_pdf_text_extraction_and_resume_skill_detection(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    class FakeReader:
        def __init__(self, _: str) -> None:
            self.pages = [SimpleNamespace(extract_text=lambda: "Python, SQL and Docker"), SimpleNamespace(extract_text=lambda: "Git")]

    monkeypatch.setattr("app.services.resume_service.PdfReader", FakeReader)
    text = extract_resume_text(tmp_path / "resume.pdf", ".pdf")

    assert text == "Python, SQL and Docker\nGit"
    assert detect_resume_skills(text) == ["docker", "git", "python", "sql"]


def test_docx_text_extraction(tmp_path) -> None:
    path = tmp_path / "resume.docx"
    document = Document()
    document.add_paragraph("Experienced with Python and FastAPI.")
    document.save(path)

    assert extract_resume_text(path, ".docx") == "Experienced with Python and FastAPI."


def test_resume_storage_uses_safe_filename_and_preserves_manual_source(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setattr(profile_service, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(settings, "upload_dir", "uploads")
    with _session() as session:
        profile = create_profile(session, "Asha", "Python Developer")
        add_manual_skills(session, profile.id, ["Python"])
        resume, detected = save_and_process_resume(
            session,
            profile.id,
            "../../untrusted name.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            _docx_bytes(tmp_path),
        )
        skills = get_profile_skills(session, profile.id)

        assert resume.original_filename == "untrusted name.docx"
        assert ".." not in resume.file_path
        assert resume.file_path.endswith(".docx")
        assert "python" in detected
        assert next(item for item in skills if item.skill.normalized_name == "python").source == "manual"


def test_invalid_file_type_and_size_are_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(UnsupportedUploadError):
        profile_service._validate_upload("resume.exe", "application/octet-stream", b"data")

    monkeypatch.setattr(settings, "max_upload_size_mb", 1)
    with pytest.raises(UploadTooLargeError):
        profile_service._validate_upload("resume.pdf", "application/pdf", b"x" * (1024 * 1024 + 1))

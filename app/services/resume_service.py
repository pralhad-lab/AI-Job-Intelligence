"""Local resume text and skill extraction; no external calls are made here."""

from pathlib import Path

from docx import Document
from pypdf import PdfReader

from app.services.extraction_service import ExtractionService


class ResumeExtractionError(Exception):
    """Raised when an uploaded document cannot be read as its claimed type."""


def extract_resume_text(file_path: Path, extension: str) -> str:
    """Extract text from a locally saved PDF or DOCX file."""

    try:
        if extension == ".pdf":
            reader = PdfReader(str(file_path))
            return "\n".join(page.extract_text() or "" for page in reader.pages).strip()
        if extension == ".docx":
            document = Document(str(file_path))
            return "\n".join(paragraph.text for paragraph in document.paragraphs).strip()
    except Exception as error:
        raise ResumeExtractionError("The uploaded resume could not be read.") from error
    raise ResumeExtractionError("Unsupported resume file type.")


def detect_resume_skills(resume_text: str) -> list[str]:
    """Return unique canonical skills found by the shared deterministic detector."""

    detections = ExtractionService().detect_skills(resume_text)
    return sorted({item.canonical for item in detections})

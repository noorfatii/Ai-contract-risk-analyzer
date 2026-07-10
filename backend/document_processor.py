"""
Handles validation and text extraction for PDF, DOCX and TXT files.
"""
import os
from fastapi import UploadFile, HTTPException
from backend.config import UPLOAD_DIR, MAX_FILE_SIZE_MB, ALLOWED_EXTENSIONS


def validate_file(file: UploadFile) -> str:
    """Validate extension and return the lowercase extension."""
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext}'. Allowed: {', '.join(ALLOWED_EXTENSIONS)}",
        )
    return ext


def save_upload(file: UploadFile, ext: str, owner_id: int) -> str:
    """Persist the uploaded file to disk and return the stored path."""
    safe_name = f"user{owner_id}_{file.filename.replace(' ', '_')}"
    dest_path = os.path.join(UPLOAD_DIR, safe_name)

    contents = file.file.read()
    size_mb = len(contents) / (1024 * 1024)
    if size_mb > MAX_FILE_SIZE_MB:
        raise HTTPException(status_code=400, detail=f"File too large ({size_mb:.1f} MB). Limit is {MAX_FILE_SIZE_MB} MB.")

    with open(dest_path, "wb") as f:
        f.write(contents)

    return dest_path


def extract_text(file_path: str, ext: str) -> str:
    """Extract plain text from a PDF, DOCX or TXT file."""
    try:
        if ext == ".txt":
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                return f.read()

        elif ext == ".pdf":
            import pdfplumber
            text_parts = []
            with pdfplumber.open(file_path) as pdf:
                for page in pdf.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text_parts.append(page_text)
            return "\n".join(text_parts)

        elif ext == ".docx":
            import docx
            doc = docx.Document(file_path)
            return "\n".join(p.text for p in doc.paragraphs if p.text.strip())

        else:
            raise ValueError(f"Unsupported extension: {ext}")

    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Failed to extract text from document: {e}")


def validate_extracted_text(text: str):
    if not text or len(text.strip()) < 30:
        raise HTTPException(
            status_code=422,
            detail="Could not extract meaningful text from this document. "
                   "It may be scanned/image-based (OCR not enabled) or corrupted.",
        )
